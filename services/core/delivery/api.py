from fastapi import APIRouter, Depends, Header, Request

from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.delivery.operations import create_delivery, get_buyer_delivery, list_buyer_deliveries, take_delivery
from core.users.roles import require_ready_role
from core.delivery.schemas import (
    CreateDeliveryRequest, DeliveryOrderDTO, TakeDeliveryRequest, TakeDeliveryResponse,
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
