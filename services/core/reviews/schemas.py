from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

InteractionType = Literal["delivery_done", "loader_rates_buyer", "seller_response", "buyer_selected"]
ReviewRoleFilter = Literal["all", "seller", "buyer", "loader"]
ReviewText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class CreateReviewRequest(BaseModel):
    interaction_type: InteractionType
    interaction_ref: int = Field(..., gt=0)
    rating: int = Field(..., ge=1, le=5)
    review_text: ReviewText | None = None


class ReviewDTO(BaseModel):
    id: int
    author_id: int
    author_name: str | None = None
    target_id: int
    rating: int
    review_text: str | None = None
    interaction_type: str
    interaction_ref: int | None = None
    target_role: str
    is_verified: bool
    created_at: datetime | None = None


class CreateReviewResponse(BaseModel):
    review: ReviewDTO
    idempotent_replay: bool = False


class RatingSummaryDTO(BaseModel):
    avg_rating: float = 0.0
    total_reviews: int = 0
    positive_count: int = 0
    negative_count: int = 0
    as_seller_avg: float | None = None
    as_buyer_avg: float | None = None
    as_loader_avg: float | None = None


class PublicProfileDTO(BaseModel):
    user_id: int
    name: str | None = None
    city: str | None = None
    organization: str | None = None
    is_verified_seller: bool = False
    rating: RatingSummaryDTO


class ReviewListResponse(BaseModel):
    items: list[ReviewDTO]
    total: int
    page: int
    limit: int
    has_next: bool
