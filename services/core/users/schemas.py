from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

AllowedRole = Literal["buyer", "seller", "loader"]


class UserProfileResponse(BaseModel):
    user_id: int
    name: str | None = None
    city: str | None = None
    role: str
    rights: str
    offerta: bool
    tfone: str | None = None
    subscription: bool | None = None
    date_end_subscription: datetime | None = None
    organization: str | None = None
    sponsor_id: int | None = None
    onboarding_required: bool


class OnboardingRequest(BaseModel):
    offerta: bool
    phone: str | None = Field(default=None, max_length=100)
    sponsor_code: str | None = Field(default=None, max_length=128)
    role: AllowedRole | None = None
    city: str | None = Field(default=None, max_length=100)


class UpdateRoleRequest(BaseModel):
    role: AllowedRole


class UpdateCityRequest(BaseModel):
    city: str = Field(max_length=100)


class SyncContactRequest(BaseModel):
    phone: str = Field(min_length=1, max_length=100)
    name: str | None = Field(default=None, max_length=100)
    sponsor_code: str | None = Field(default=None, max_length=128)
    offerta: bool | None = None
