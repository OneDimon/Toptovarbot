from fastapi import APIRouter, Depends, Header, Request

from core.auth import require_service_token
from core.delivery.operations import take_delivery
from core.delivery.schemas import TakeDeliveryRequest, TakeDeliveryResponse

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
