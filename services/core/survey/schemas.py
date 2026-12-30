from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

_PHOTO_PLACEHOLDERS = {"none", "null", "нет", "не указано"}


class AnalogItem(BaseModel):
    name: str = Field(min_length=1, max_length=500)
    price: float = Field(gt=0)
    photo_url: str | None = None
    comment: str | None = None


class SurveyPhotoUpload(BaseModel):
    photo_url: str


class CreateSurveyRequest(BaseModel):
    buyer_id: int | None = None
    category_id: int | None = None
    category_name: str | None = None
    product_name: str = Field(min_length=1, max_length=500)
    photo_url: str = Field(..., min_length=1, max_length=1000)
    status: Literal["draft", "active"] = "active"
    seller_ids: list[int] = Field(default_factory=list)

    @field_validator("photo_url")
    @classmethod
    def validate_photo_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or cleaned.casefold() in _PHOTO_PLACEHOLDERS:
            raise ValueError("photo_url must be a non-empty photo reference")
        return cleaned


class SurveyWindowResponse(BaseModel):
    start_time: str
    end_time: str
    open: bool
    next_open_at: datetime | None = None


class SurveyResponse(BaseModel):
    id: int
    buyer_id: int
    category_id: int | None = None
    category_name: str | None = None
    product_name: str
    photo_url: str | None = None
    status: str
    result_hash: str
    assigned_sellers_count: int = 0
    intermediate_notified_at: datetime | None = None
    final_notified_at: datetime | None = None
    created_at: datetime
    scheduled_at: datetime | None = None


class SellerAssignmentItem(BaseModel):
    assignment_id: int
    survey_id: int
    seller_id: int
    status: str
    category_id: int | None = None
    category_name: str | None = None
    product_name: str
    photo_url: str | None = None
    created_at: datetime
    expires_at: datetime | None = None
    remaining_seconds: int | None = None
    is_expired: bool = False


class SellerRequestsCountResponse(BaseModel):
    pending_count: int = 0


class SellerRespondRequest(BaseModel):
    seller_id: int | None = None
    response_type: Literal["in_stock", "out_of_stock", "similar", "waiting"]
    price: float | None = Field(default=None, gt=0)
    quantity: int | None = Field(default=None, gt=0)
    photo_url: str | None = None
    analogs: list[AnalogItem] | None = None
    wait_days: int | None = None
    comment: str | None = None
    expected_on: date | None = None

    @model_validator(mode="after")
    def validate_by_type(self) -> "SellerRespondRequest":
        if self.response_type == "in_stock":
            if self.price is None or self.quantity is None:
                raise ValueError("in_stock response requires price and quantity")
        elif self.response_type == "similar":
            if not self.analogs:
                raise ValueError("similar response requires at least one analog")
        elif self.response_type == "waiting":
            if self.expected_on is None and self.wait_days not in (1, 3, 5, 7):
                raise ValueError("waiting response requires wait_days in (1, 3, 5, 7)")
        if self.expected_on is not None and self.response_type not in ("waiting", "out_of_stock"):
            raise ValueError("expected_on requires a waiting or out_of_stock response")
        return self


class SellerResponseOut(BaseModel):
    id: int
    survey_id: int
    assignment_id: int
    seller_id: int
    seller_name: str | None = None
    seller_organization: str | None = None
    seller_market: str | None = None
    seller_address: str | None = None
    response_type: str
    price: float | None = None
    quantity: int | None = None
    photo_url: str | None = None
    analogs: list[dict[str, Any]] | None = None
    wait_days: int | None = None
    comment: str | None = None
    created_at: datetime
    from_cache: bool = False
    expected_on: date | None = None


class SurveyResultsResponse(BaseModel):
    survey: SurveyResponse
    responses: list[SellerResponseOut]
    total_assignments: int
    answered_count: int


class OutboxProcessResponse(BaseModel):
    processed_count: int
    events: list[dict[str, Any]]
    dispatched_count: int = 0


class BuyerSurveyHistoryItem(BaseModel):
    id: int
    category_id: int | None = None
    category_name: str | None = None
    product_name: str
    photo_url: str | None = None
    status: str
    result_hash: str
    assigned_sellers_count: int = 0
    answered_count: int = 0
    created_at: datetime
    expires_at: datetime | None = None
    is_expired: bool = False
    scheduled_at: datetime | None = None


class BuyerSurveyHistoryResponse(BaseModel):
    total: int = 0
    items: list[BuyerSurveyHistoryItem] = Field(default_factory=list)
