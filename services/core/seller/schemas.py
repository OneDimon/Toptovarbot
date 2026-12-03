from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

ContactType = Literal["telegram", "whatsapp_link", "admin_vk_link"]


class LocationPayload(BaseModel):
    name_of_place: str | None = Field(default=None, max_length=50)
    sector: str | None = Field(default=None, max_length=50)
    building: str | None = Field(default=None, max_length=50)
    floar: str | None = Field(default=None, max_length=50)
    line: str | None = Field(default=None, max_length=50)
    place: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=50)
    photo: str | None = Field(default=None, max_length=100)


class LocationResponse(BaseModel):
    id: int
    user_id: int
    name_of_place: str | None = None
    sector: str | None = None
    building: str | None = None
    floar: str | None = None
    line: str | None = None
    place: str | None = None
    address: str | None = None
    photo: str | None = None
    photo_media_id: UUID | None = None


class ContactCreateRequest(BaseModel):
    contacts_type: ContactType
    contacts: str = Field(min_length=1, max_length=50)


class ContactUpdateRequest(BaseModel):
    contacts: str = Field(min_length=1, max_length=50)


class ContactResponse(BaseModel):
    id: int
    user_id: int
    contacts_type: str
    contacts: str

    @field_validator("contacts_type", "contacts", mode="before")
    @classmethod
    def normalize_legacy_null(cls, value: str | None) -> str:
        return value if value is not None else ""


class OrganizationUpdateRequest(BaseModel):
    organization: str = Field(min_length=1, max_length=100)


class OrganizationResponse(BaseModel):
    user_id: int
    organization: str | None = None


class MediaUploadResponse(BaseModel):
    id: UUID
    content_type: str
    size_bytes: int
    sha256: str


class SellerProfileResponse(BaseModel):
    user_id: int
    organization: str | None = None
    location: LocationResponse | None = None
    contacts: list[ContactResponse] = Field(default_factory=list)
