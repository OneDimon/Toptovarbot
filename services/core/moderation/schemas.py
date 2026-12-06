from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
OptionalText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class SellerSearchItemDTO(BaseModel):
    seller_id: int
    name: str | None = None
    organization: str | None = None
    address: str | None = None
    name_of_place: str | None = None
    seller_photo: str | None = None


class CreateLocationCheckRequest(BaseModel):
    seller_id: int = Field(..., gt=0)
    text_address: ShortText
    photo: ShortText
    comment_loader: OptionalText | None = None


class LocationCheckDTO(BaseModel):
    id: int
    seller_id: int
    seller_name: str | None = None
    loader_id: int
    loader_name: str | None = None
    confirmind_id: int | None = None
    text_address: str | None = None
    comment_loader: str | None = None
    photo: str | None = None
    seller_photo: str | None = None
    checked: bool
    confirmed: bool
    comment_admin: str | None = None
    date_confirmed: datetime | None = None


class LocationCheckDecisionRequest(BaseModel):
    approved: bool
    comment_admin: OptionalText | None = None


class LocationCheckResponse(BaseModel):
    check: LocationCheckDTO
    idempotent_replay: bool = False


class GrantAdminRequest(BaseModel):
    target_user_id: int = Field(..., gt=0)


class GrantAdminResponse(BaseModel):
    target_user_id: int
    rights: Literal["admin"]
    already_admin: bool = False


class AdminAuditDTO(BaseModel):
    id: int
    actor_user_id: int
    action: str
    target_user_id: int | None = None
    details: dict
    created_at: datetime
