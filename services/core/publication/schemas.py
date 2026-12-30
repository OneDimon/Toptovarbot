from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


_PHOTO_PLACEHOLDERS = {"none", "null", "нет", "не указано"}


class PublishProductRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1, max_length=1000)
    category: str = Field(..., min_length=1, max_length=100)
    category_two: str = Field(default="", max_length=100)
    category_three: str = Field(default="", max_length=100)
    price: int
    quantity: int | None = Field(default=None, ge=0)
    photo: str = Field(..., min_length=1, max_length=1000)

    @field_validator("price")
    @classmethod
    def validate_price(cls, value: int) -> int:
        if value < 0:
            raise ValueError("price must be >= 0")
        return value

    @field_validator("photo")
    @classmethod
    def validate_photo(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("photo must not be empty")
        if cleaned.casefold() in _PHOTO_PLACEHOLDERS:
            raise ValueError("photo must not be a placeholder")
        return cleaned


class ProductDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    description: str
    category: str
    category_two: str
    category_three: str
    price: int
    quantity: int | None = None
    photo: str
    date_publication: date
    available: bool = True
    publication_status: str = "saved"
    delivery_error: str | None = None
    outbox_event_id: int | None = None
    published_at: datetime | None = None


class PublishProductResponse(BaseModel):
    product: ProductDTO
    outbox_event_id: int
    idempotent_replay: bool = False


class ProductListResponse(BaseModel):
    items: list[ProductDTO]


class ProductAvailabilityRequest(BaseModel):
    available: bool
    price: int | None = Field(default=None, ge=0)
    quantity: int | None = Field(default=None, ge=0)
    republish: bool = False


class ProductFeedItemDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    description: str
    category: str
    category_two: str
    category_three: str
    price: int
    quantity: int | None = None
    photo_url: str
    date_publication: date | None = None
    published_at: datetime | None = None
    seller_organization: str | None = None
    seller_market: str | None = None
    seller_location_summary: str | None = None
    seller_rating_avg: float = 0.0
    seller_rating_count: int = 0


class ProductFeedResponse(BaseModel):
    items: list[ProductFeedItemDTO]
    next_cursor: int | None = None
    has_more: bool = False
    categories: list[str] = Field(default_factory=list)
    markets: list[str] = Field(default_factory=list)


class OutboxEventDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    aggregate_type: str
    aggregate_id: str
    payload: dict[str, Any]
    status: str
    attempts: int
    available_at: datetime
    created_at: datetime
    processed_at: datetime | None = None
    last_error: str | None = None


class OutboxClaimRequest(BaseModel):
    limit: int = Field(default=10, ge=1, le=100)


class OutboxClaimResponse(BaseModel):
    events: list[OutboxEventDTO]


class OutboxResultRequest(BaseModel):
    status: Literal["published", "failed", "pending", "unhandled", "dead"]
    error: str | None = None
    retry_delay_seconds: int = Field(default=60, ge=1, le=86400)


class OutboxResultResponse(BaseModel):
    event: OutboxEventDTO
