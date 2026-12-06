from decimal import Decimal
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from core.auth import require_service_token
from core.payments.stub import StubPaymentService

internal_router = APIRouter(
    prefix="/internal/v1/payments",
    tags=["payments"],
    dependencies=[Depends(require_service_token)],
)

_stub = StubPaymentService()


class StubPaymentEventRequest(BaseModel):
    user_id: int
    payment_method: str = "stub"
    payment_id: str
    amount: Decimal
    status: str = "completed"
    description: str | None = None


@internal_router.post("/stub/event")
def internal_stub_payment_event(payload: StubPaymentEventRequest, request: Request) -> dict:
    with request.app.state.db_pool.connection() as conn:
        return _stub.handle_event(
            conn,
            user_id=payload.user_id,
            payment_method=payload.payment_method,
            payment_id=payload.payment_id,
            amount=payload.amount,
            status=payload.status,
            description=payload.description,
        )
