from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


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
    photo_done: str | None = None
    comment_done: str | None = None
    created_at: datetime | None = None
    taken_at: datetime | None = None
    in_progress_at: datetime | None = None
    done_at: datetime | None = None
    matches_location: bool | None = None


class TakeDeliveryResponse(BaseModel):
    order: DeliveryOrderDTO
    outbox_event_id: int
    idempotent_replay: bool = False


class StartDeliveryRequest(BaseModel):
    order_id: int = Field(..., gt=0)
    loader_id: int = Field(..., gt=0)


DeliveryText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


DeliveryAddress = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class CompleteDeliveryRequest(BaseModel):
    photo_done: DeliveryText
    comment_done: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class InternalCompleteDeliveryRequest(CompleteDeliveryRequest):
    order_id: int = Field(..., gt=0)
    loader_id: int = Field(..., gt=0)


class DeliveryTransitionResponse(BaseModel):
    order: DeliveryOrderDTO
    outbox_event_id: int
    idempotent_replay: bool = False


class CreateDeliveryRequest(BaseModel):
    description: DeliveryText
    address_from: DeliveryAddress
    address_to: DeliveryAddress
