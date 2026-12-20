from fastapi import APIRouter, Depends, File, Header, Request, UploadFile
from fastapi.responses import FileResponse

from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.auth.service import require_service_token
from core.seller.operations import (
    add_seller_contact,
    assert_owner,
    edit_seller_contact,
    get_location_photo_file,
    get_seller_profile,
    list_seller_contacts,
    remove_seller_contact,
    save_location,
    save_organization,
    upload_location_photo,
)
from core.seller.schemas import (
    ContactCreateRequest,
    ContactResponse,
    ContactUpdateRequest,
    LocationPayload,
    LocationResponse,
    MediaUploadResponse,
    OrganizationResponse,
    OrganizationUpdateRequest,
    SellerProfileResponse,
)

public_router = APIRouter(prefix="/api/v1/seller", tags=["seller"])
internal_router = APIRouter(
    prefix="/internal/v1/seller",
    tags=["seller"],
    dependencies=[Depends(require_service_token)],
)


@public_router.get("/profile", response_model=SellerProfileResponse)
def get_my_seller_profile(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SellerProfileResponse:
    with request.app.state.db_pool.connection() as conn:
        return get_seller_profile(conn, session.user_id)


@public_router.put(
    "/location",
    response_model=LocationResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def put_my_location(
    payload: LocationPayload,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> LocationResponse:
    with request.app.state.db_pool.connection() as conn:
        return save_location(conn, session.user_id, payload)


@public_router.put(
    "/profile/{target_user_id}/location",
    response_model=LocationResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def put_user_location(
    target_user_id: int,
    payload: LocationPayload,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> LocationResponse:
    assert_owner(session.user_id, target_user_id)
    with request.app.state.db_pool.connection() as conn:
        return save_location(conn, target_user_id, payload)


@public_router.get("/location/photo", response_class=FileResponse)
def get_my_location_photo(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> FileResponse:
    with request.app.state.db_pool.connection() as conn:
        path, content_type = get_location_photo_file(conn, session.user_id)
    return FileResponse(
        path,
        media_type=content_type,
        headers={"Cache-Control": "private, no-store"},
    )


@public_router.post(
    "/location/photo",
    response_model=MediaUploadResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
async def post_my_location_photo(
    request: Request,
    file: UploadFile = File(...),
    session: SessionUser = Depends(get_current_session),
) -> MediaUploadResponse:
    raw = await file.read()
    with request.app.state.db_pool.connection() as conn:
        return upload_location_photo(
            conn,
            session.user_id,
            raw,
            declared_content_type=file.content_type,
        )


@public_router.get("/contacts", response_model=list[ContactResponse])
def get_my_contacts(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> list[ContactResponse]:
    with request.app.state.db_pool.connection() as conn:
        return list_seller_contacts(conn, session.user_id)


@public_router.post(
    "/contacts",
    response_model=ContactResponse,
    status_code=201,
    responses={409: {"description": "Idempotency key already used with a different payload"}},
    dependencies=[Depends(require_csrf_and_origin)],
)
def post_my_contact(
    payload: ContactCreateRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(
        default="",
        alias="Idempotency-Key",
        max_length=255,
        description="Reuse this key to retry the same contact creation.",
    ),
) -> ContactResponse:
    with request.app.state.db_pool.connection() as conn:
        return add_seller_contact(conn, session.user_id, payload, idempotency_key)


@public_router.patch(
    "/contacts/{contact_id}",
    response_model=ContactResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def patch_my_contact(
    contact_id: int,
    payload: ContactUpdateRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> ContactResponse:
    with request.app.state.db_pool.connection() as conn:
        return edit_seller_contact(conn, session.user_id, contact_id, payload)


@public_router.delete(
    "/contacts/{contact_id}",
    status_code=204,
    dependencies=[Depends(require_csrf_and_origin)],
)
def delete_my_contact(
    contact_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> None:
    with request.app.state.db_pool.connection() as conn:
        remove_seller_contact(conn, session.user_id, contact_id)


@public_router.put(
    "/organization",
    response_model=OrganizationResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def put_my_organization(
    payload: OrganizationUpdateRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> OrganizationResponse:
    with request.app.state.db_pool.connection() as conn:
        return save_organization(conn, session.user_id, payload)


@public_router.put(
    "/profile/{target_user_id}/organization",
    response_model=OrganizationResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def put_user_organization(
    target_user_id: int,
    payload: OrganizationUpdateRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> OrganizationResponse:
    assert_owner(session.user_id, target_user_id)
    with request.app.state.db_pool.connection() as conn:
        return save_organization(conn, target_user_id, payload)


# --- Internal endpoints for Telegram bot ---


@internal_router.get("/{user_id}/profile", response_model=SellerProfileResponse)
def internal_get_profile(user_id: int, request: Request) -> SellerProfileResponse:
    with request.app.state.db_pool.connection() as conn:
        return get_seller_profile(conn, user_id)


@internal_router.put("/{user_id}/location", response_model=LocationResponse)
def internal_put_location(
    user_id: int, payload: LocationPayload, request: Request
) -> LocationResponse:
    with request.app.state.db_pool.connection() as conn:
        return save_location(conn, user_id, payload)


@internal_router.post("/{user_id}/location/photo", response_model=MediaUploadResponse)
async def internal_post_location_photo(
    user_id: int,
    request: Request,
    file: UploadFile = File(...),
) -> MediaUploadResponse:
    raw = await file.read()
    with request.app.state.db_pool.connection() as conn:
        return upload_location_photo(
            conn,
            user_id,
            raw,
            declared_content_type=file.content_type,
        )


@internal_router.get("/{user_id}/contacts", response_model=list[ContactResponse])
def internal_list_contacts(user_id: int, request: Request) -> list[ContactResponse]:
    with request.app.state.db_pool.connection() as conn:
        return list_seller_contacts(conn, user_id)


@internal_router.post("/{user_id}/contacts", response_model=ContactResponse, status_code=201)
def internal_post_contact(
    user_id: int, payload: ContactCreateRequest, request: Request
) -> ContactResponse:
    with request.app.state.db_pool.connection() as conn:
        return add_seller_contact(conn, user_id, payload)


@internal_router.patch("/{user_id}/contacts/{contact_id}", response_model=ContactResponse)
def internal_patch_contact(
    user_id: int,
    contact_id: int,
    payload: ContactUpdateRequest,
    request: Request,
) -> ContactResponse:
    with request.app.state.db_pool.connection() as conn:
        return edit_seller_contact(conn, user_id, contact_id, payload)


@internal_router.delete("/{user_id}/contacts/{contact_id}", status_code=204)
def internal_delete_contact(
    user_id: int, contact_id: int, request: Request
) -> None:
    with request.app.state.db_pool.connection() as conn:
        remove_seller_contact(conn, user_id, contact_id)


@internal_router.put("/{user_id}/organization", response_model=OrganizationResponse)
def internal_put_organization(
    user_id: int, payload: OrganizationUpdateRequest, request: Request
) -> OrganizationResponse:
    with request.app.state.db_pool.connection() as conn:
        return save_organization(conn, user_id, payload)
