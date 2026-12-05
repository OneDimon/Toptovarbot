from datetime import datetime
from pydantic import BaseModel, Field


class TakeDeliveryRequest(BaseModel):
    order_id: int = Field(..., gt=0)
    loader_id: int = Field(..., gt=0)


class DeliveryOrderDTO(BaseModel):
    id: int
    buyer_id: int
    loader_id: int | None
    seller_id: int | None
    description: str
    address_from: str
    address_to: str
    status: str
    created_at: datetime | None = None
    taken_at: datetime | None = None


class TakeDeliveryResponse(BaseModel):
    order: DeliveryOrderDTO
    outbox_event_id: int
    idempotent_replay: bool = False
