from datetime import datetime
from typing import Annotated, Literal
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from core.seller.schemas import ContactResponse, LocationResponse

AllowedRole = Literal["buyer", "seller", "loader"]
LoaderLine = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{1,50}$")]


def is_valid_city(city: str | None) -> bool:
    value = normalize("NFC", (city or "").strip())
    return (
        1 <= len(value) <= 100
        and value.casefold() not in {"не указан", "не указано", "нет данных"}
        and any(char.isalpha() for char in value)
        and all(char.isalnum() or char in " -.'’" for char in value)
    )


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
    phone: str | None = Field(
        default=None, max_length=100, description="An existing matching Telegram contact. Cannot update it."
    )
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


class RoleReadiness(BaseModel):
    ready: bool
    missing: list[str]


class BuyerRoleSettings(RoleReadiness):
    city: str | None


class SellerRoleSettings(RoleReadiness):
    organization: str | None
    location: LocationResponse | None
    contacts: list[ContactResponse]


class LoaderLocation(BaseModel):
    name_of_place: str | None = Field(default=None, max_length=50)
    sector: str | None = Field(default=None, max_length=50)
    building: str | None = Field(default=None, max_length=50)
    floar: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=50)
    lines: list[str] = Field(default_factory=list)


class LoaderLocationUpdate(LoaderLocation):
    model_config = ConfigDict(extra="forbid")

    lines: list[LoaderLine] = Field(default_factory=list, max_length=200)


class LoaderRoleSettings(RoleReadiness):
    location: LoaderLocation | None


class RoleSettingsResponse(BaseModel):
    buyer: BuyerRoleSettings
    seller: SellerRoleSettings
    loader: LoaderRoleSettings
