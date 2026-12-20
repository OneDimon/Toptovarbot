from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ActivityEventDTO(BaseModel):
    id: int
    created_at: datetime
    event_category: str
    event_name: str
    status: str
    actor_user_id: int | None = None
    subject_user_id: int | None = None
    amount_coins: float | None = None
    amount_rub: float | None = None
    balance_before: float | None = None
    balance_after: float | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    idempotency_key: str | None = None
    source: str
    metadata: dict[str, Any]


class ActivityEventListResponse(BaseModel):
    total: int
    items: list[ActivityEventDTO]


class ActivitySummaryResponse(BaseModel):
    total_events: int
    by_category: dict[str, int]
    by_status: dict[str, int]
    rejections_by_reason: dict[str, int]
    topup_completed_coins: float
    topup_completed_rub: float
    subscription_coins: float
    withdrawal_approved_coins: float
    withdrawal_pending_coins: float
