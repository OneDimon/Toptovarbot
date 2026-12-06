from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class SubscriptionStatusDTO(BaseModel):
    user_id: int
    active: bool
    date_end_subscription: str | None = None
    days_left: int = 0
    rank: str = "ASSISTANT"
    day_price: float = 2.0
    month_price: float = 20.0
    coins_balance: float = 0.0
    extension_rule: str = "extend_from_end"


class PurchaseSubscriptionRequest(BaseModel):
    plan: Literal["day", "month"]
    expected_price: Decimal = Field(gt=0)


class PurchaseSubscriptionResponse(BaseModel):
    plan: str
    price: float
    coins_balance: float
    date_end_subscription: str
    extended: bool
    transaction_id: int
    idempotent_replay: bool = False
