from fastapi import APIRouter, Depends, Header, Request

from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.subscription.operations import get_subscription_status, purchase_subscription
from core.subscription.schemas import (
    PurchaseSubscriptionRequest,
    PurchaseSubscriptionResponse,
    SubscriptionStatusDTO,
)

public_router = APIRouter(prefix="/api/v1/subscriptions", tags=["subscriptions"])
internal_router = APIRouter(
    prefix="/internal/v1/subscriptions",
    tags=["subscriptions"],
    dependencies=[Depends(require_service_token)],
)


@public_router.get("/me", response_model=SubscriptionStatusDTO)
def public_get_my_subscription(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SubscriptionStatusDTO:
    with request.app.state.db_pool.connection() as conn:
        return get_subscription_status(conn, session.user_id)


@public_router.post(
    "/purchase",
    response_model=PurchaseSubscriptionResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_purchase_subscription(
    payload: PurchaseSubscriptionRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> PurchaseSubscriptionResponse:
    with request.app.state.db_pool.connection() as conn:
        return purchase_subscription(
            conn,
            user_id=session.user_id,
            payload=payload,
            idempotency_key=idempotency_key,
        )


@internal_router.get("/{user_id}", response_model=SubscriptionStatusDTO)
def internal_get_subscription(
    user_id: int,
    request: Request,
) -> SubscriptionStatusDTO:
    with request.app.state.db_pool.connection() as conn:
        return get_subscription_status(conn, user_id)
