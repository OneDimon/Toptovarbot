import os
from pathlib import Path
from uuid import UUID
from fastapi import APIRouter, Depends, Header, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response

from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.auth.service import require_service_token
from core.errors import CoreError
from core.seller.media import MAX_PHOTO_BYTES, store_media_bytes
from core.publication.operations import (
    claim_outbox,
    get_product,
    get_public_product_photo,
    get_public_product_photo_file,
    list_product_feed,
    list_user_products,
    publish_product,
    update_product_availability,
    report_outbox_result,
)
from core.publication.schemas import (
    OutboxClaimRequest,
    OutboxClaimResponse,
    OutboxResultRequest,
    OutboxResultResponse,
    ProductDTO,
    ProductAvailabilityRequest,
    ProductFeedResponse,
    ProductListResponse,
    PublishProductRequest,
    PublishProductResponse,
)
from core.users.roles import require_ready_role

public_router = APIRouter(prefix="/api/v1/products", tags=["publication"])
internal_router = APIRouter(
    prefix="/internal/v1",
    tags=["publication"],
    dependencies=[Depends(require_service_token)],
)


@public_router.post(
    "/photos",
    status_code=201,
    dependencies=[Depends(require_csrf_and_origin)],
)
async def public_upload_product_photo(
    request: Request,
    file: UploadFile,
    session: SessionUser = Depends(get_current_session),
) -> dict[str, str]:
    raw = await file.read(MAX_PHOTO_BYTES + 1)
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "seller")
        media = store_media_bytes(
            conn,
            owner_user_id=session.user_id,
            raw_bytes=raw,
            declared_content_type=file.content_type,
            namespace="product",
        )
    return {"photo_url": f"/api/v1/products/photos/{media['id']}"}


@public_router.get("/photos/{media_id}", response_class=FileResponse)
def public_get_product_photo(
    media_id: UUID,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> FileResponse:
    with request.app.state.db_pool.connection() as conn:
        media = conn.execute(
            "SELECT storage_key, content_type FROM core_media WHERE id = %s AND starts_with(storage_key, 'product/')",
            (media_id,),
        ).fetchone()
    if not media:
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    path = Path(os.getenv("CORE_MEDIA_DIR", "/tmp/toptovar_media")) / media["storage_key"]
    if not path.is_file():
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    return FileResponse(path, media_type=media["content_type"], headers={"Cache-Control": "private, no-store"})


@public_router.post(
    "/publish",
    response_model=PublishProductResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_publish_product(
    payload: PublishProductRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> PublishProductResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "seller")
        return publish_product(
            conn,
            user_id=session.user_id,
            payload=payload,
            idempotency_key=idempotency_key,
        )


@public_router.get("", response_model=ProductListResponse)
def public_list_products(
    request: Request,
    q: str = Query(default="", max_length=100),
    session: SessionUser = Depends(get_current_session),
) -> ProductListResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "seller")
        return list_user_products(conn, user_id=session.user_id, q=q)


@public_router.patch(
    "/{product_id}/availability",
    response_model=ProductDTO,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_update_product_availability(
    product_id: int,
    payload: ProductAvailabilityRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> ProductDTO:
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "seller")
        return update_product_availability(
            conn, product_id=product_id, user_id=session.user_id,
            payload=payload, idempotency_key=idempotency_key,
        )


@public_router.get("/feed", response_model=ProductFeedResponse)
def public_get_product_feed(
    request: Request,
    cursor: int | None = Query(default=None, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
    q: str = Query(default="", max_length=200),
    category: str = Query(default="", max_length=100),
    market: str = Query(default="", max_length=100),
) -> ProductFeedResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return list_product_feed(
            conn,
            cursor=cursor,
            limit=limit,
            q=q,
            category=category,
            market=market,
        )


@public_router.get("/{product_id}/photo")
def public_get_product_photo_proxy(
    product_id: int,
    request: Request,
) -> Response:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        payload, content_type = get_public_product_photo(conn, product_id=product_id)
    headers = {"Cache-Control": "public, max-age=300"}
    if isinstance(payload, bytes):
        return Response(content=payload, media_type=content_type, headers=headers)
    return FileResponse(payload, media_type=content_type, headers=headers)


@public_router.get("/{product_id}", response_model=ProductDTO)
def public_get_product(
    product_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> ProductDTO:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "seller")
        product = get_product(conn, product_id=product_id)
        if product.user_id != session.user_id:
            raise CoreError("forbidden", "Это товар другого продавца", status_code=403)
        return product


@internal_router.post("/products/publish", response_model=PublishProductResponse)
def internal_publish_product(
    payload: PublishProductRequest,
    request: Request,
    acting_user_id: int | None = Header(default=None, alias="X-TT-Acting-User"),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> PublishProductResponse:
    if acting_user_id is None:
        raise CoreError(
            code="missing_acting_user",
            message="X-TT-Acting-User header is required",
            status_code=400,
        )
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return publish_product(
            conn,
            user_id=acting_user_id,
            payload=payload,
            idempotency_key=idempotency_key,
            reuse_duplicate=True,
        )


@internal_router.post("/outbox/claim", response_model=OutboxClaimResponse)
def internal_claim_outbox(
    payload: OutboxClaimRequest,
    request: Request,
) -> OutboxClaimResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return claim_outbox(conn, limit=payload.limit)


@internal_router.post("/outbox/{event_id}/result", response_model=OutboxResultResponse)
def internal_outbox_result(
    event_id: int,
    payload: OutboxResultRequest,
    request: Request,
) -> OutboxResultResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return report_outbox_result(conn, event_id=event_id, payload=payload)
