import os
from pathlib import Path
from uuid import UUID
from fastapi import APIRouter, Depends, Header, Request, UploadFile
from fastapi.responses import FileResponse
from core.errors import CoreError

from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.seller.media import MAX_PHOTO_BYTES, store_media_bytes
from core.delivery.operations import (
    complete_delivery,
    create_delivery,
    get_buyer_delivery,
    list_buyer_deliveries,
    list_loader_deliveries,
    list_open_deliveries_for_loader,
    start_delivery,
    take_delivery,
)
from core.users.roles import require_ready_role
from core.delivery.schemas import (
    CompleteDeliveryRequest,
    CreateDeliveryRequest,
    DeliveryOrderDTO,
    DeliveryTransitionResponse,
    TakeDeliveryRequest,
    TakeDeliveryResponse,
)

public_router = APIRouter(prefix="/api/v1/deliveries", tags=["delivery"])

router = APIRouter(
    prefix="/internal/v1/delivery",
    tags=["delivery"],
    dependencies=[Depends(require_service_token)],
)


@router.post("/take", response_model=TakeDeliveryResponse)
def take_delivery_endpoint(
    payload: TakeDeliveryRequest,
    request: Request,
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> TakeDeliveryResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return take_delivery(conn, payload=payload, idempotency_key=idempotency_key)



@public_router.post("", status_code=201, dependencies=[Depends(require_csrf_and_origin)])
def public_create_delivery(
    payload: CreateDeliveryRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    key: str = Header(alias="Idempotency-Key"),
) -> DeliveryOrderDTO:
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        return create_delivery(conn, session.user_id, payload, key)


@public_router.get("")
def public_list_deliveries(
    request: Request, session: SessionUser = Depends(get_current_session),
) -> list[DeliveryOrderDTO]:
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        return list_buyer_deliveries(conn, session.user_id)


@public_router.post(
    "/photos",
    status_code=201,
    dependencies=[Depends(require_csrf_and_origin)],
)
async def public_upload_delivery_photo(
    request: Request,
    file: UploadFile,
    session: SessionUser = Depends(get_current_session),
) -> dict[str, str]:
    raw = await file.read(MAX_PHOTO_BYTES + 1)
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "loader")
        media = store_media_bytes(
            conn,
            owner_user_id=session.user_id,
            raw_bytes=raw,
            declared_content_type=file.content_type,
            namespace="delivery",
        )
    return {"photo_url": f"/api/v1/deliveries/photos/{media['id']}"}


@public_router.get("/photos/{media_id}", response_class=FileResponse)
def public_get_delivery_photo(
    media_id: UUID,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> FileResponse:
    with request.app.state.db_pool.connection() as conn:
        media = conn.execute(
            "SELECT storage_key, content_type FROM core_media WHERE id = %s AND starts_with(storage_key, 'delivery/')",
            (media_id,),
        ).fetchone()
    if not media:
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    path = Path(os.getenv("CORE_MEDIA_DIR", "/tmp/toptovar_media")) / media["storage_key"]
    if not path.is_file():
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    return FileResponse(path, media_type=media["content_type"], headers={"Cache-Control": "private, no-store"})


@public_router.get("/loader/open", response_model=list[DeliveryOrderDTO])
def public_list_loader_open_deliveries(
    request: Request,
    only_matching: bool = False,
    session: SessionUser = Depends(get_current_session),
) -> list[DeliveryOrderDTO]:
    with request.app.state.db_pool.connection() as conn:
        return list_open_deliveries_for_loader(
            conn, session.user_id, only_matching=only_matching
        )


@public_router.get("/loader/mine", response_model=list[DeliveryOrderDTO])
def public_list_loader_mine(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> list[DeliveryOrderDTO]:
    with request.app.state.db_pool.connection() as conn:
        return list_loader_deliveries(conn, session.user_id)


@public_router.get("/{order_id}")
def public_get_delivery(
    order_id: int, request: Request, session: SessionUser = Depends(get_current_session),
) -> DeliveryOrderDTO:
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        return get_buyer_delivery(conn, session.user_id, order_id)


@public_router.post(
    "/{order_id}/take",
    response_model=TakeDeliveryResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_take_delivery(
    order_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> TakeDeliveryResponse:
    with request.app.state.db_pool.connection() as conn:
        return take_delivery(
            conn,
            payload=TakeDeliveryRequest(order_id=order_id, loader_id=session.user_id),
            idempotency_key=idempotency_key,
        )


@public_router.post(
    "/{order_id}/start",
    response_model=DeliveryTransitionResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_start_delivery(
    order_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> DeliveryTransitionResponse:
    with request.app.state.db_pool.connection() as conn:
        return start_delivery(
            conn,
            order_id=order_id,
            loader_id=session.user_id,
            idempotency_key=idempotency_key,
        )


@public_router.post(
    "/{order_id}/complete",
    response_model=DeliveryTransitionResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_complete_delivery(
    order_id: int,
    payload: CompleteDeliveryRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> DeliveryTransitionResponse:
    with request.app.state.db_pool.connection() as conn:
        return complete_delivery(
            conn,
            order_id=order_id,
            loader_id=session.user_id,
            photo_done=payload.photo_done,
            comment_done=payload.comment_done,
            idempotency_key=idempotency_key,
        )


@router.post("/orders", status_code=201)
def bot_create_delivery(
    payload: CreateDeliveryRequest,
    request: Request,
    buyer_id: int = Header(alias="X-TT-Acting-User", gt=0),
    key: str = Header(alias="Idempotency-Key"),
) -> DeliveryOrderDTO:
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, buyer_id, "buyer")
        return create_delivery(conn, buyer_id, payload, key)


@router.get("/orders")
def bot_list_deliveries(
    request: Request,
    buyer_id: int = Header(alias="X-TT-Acting-User", gt=0),
) -> list[DeliveryOrderDTO]:
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, buyer_id, "buyer")
        return list_buyer_deliveries(conn, buyer_id)


@router.get("/loader/open", response_model=list[DeliveryOrderDTO])
def bot_list_loader_open_deliveries(
    request: Request,
    only_matching: bool = False,
    loader_id: int = Header(alias="X-TT-Acting-User", gt=0),
) -> list[DeliveryOrderDTO]:
    with request.app.state.db_pool.connection() as conn:
        return list_open_deliveries_for_loader(conn, loader_id, only_matching=only_matching)


@router.get("/loader/mine", response_model=list[DeliveryOrderDTO])
def bot_list_loader_mine(
    request: Request,
    loader_id: int = Header(alias="X-TT-Acting-User", gt=0),
) -> list[DeliveryOrderDTO]:
    with request.app.state.db_pool.connection() as conn:
        return list_loader_deliveries(conn, loader_id)


@router.post("/{order_id}/start", response_model=DeliveryTransitionResponse)
def bot_start_delivery(
    order_id: int,
    request: Request,
    loader_id: int = Header(alias="X-TT-Acting-User", gt=0),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> DeliveryTransitionResponse:
    with request.app.state.db_pool.connection() as conn:
        return start_delivery(
            conn,
            order_id=order_id,
            loader_id=loader_id,
            idempotency_key=idempotency_key,
        )


@router.post("/{order_id}/complete", response_model=DeliveryTransitionResponse)
def bot_complete_delivery(
    order_id: int,
    payload: CompleteDeliveryRequest,
    request: Request,
    loader_id: int = Header(alias="X-TT-Acting-User", gt=0),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> DeliveryTransitionResponse:
    with request.app.state.db_pool.connection() as conn:
        return complete_delivery(
            conn,
            order_id=order_id,
            loader_id=loader_id,
            photo_done=payload.photo_done,
            comment_done=payload.comment_done,
            idempotency_key=idempotency_key,
        )
