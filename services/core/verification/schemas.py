from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class VerificationRequestResponse(BaseModel):
    task_id: int
    qr_token: str
    qr_link: str
    status: str
    expires_at: datetime | None = None


class VerificationTaskDTO(BaseModel):
    id: int
    seller_id: int
    seller_name: str | None = None
    organization: str | None = None
    address: str | None = None
    name_of_place: str | None = None
    verifier_id: int | None = None
    status: str
    contacts_matched: int = 0
    bonus_paid: bool = False
    bonus_amount: int = 5
    created_at: datetime | None = None
    expires_at: datetime | None = None


class TakeVerificationResponse(BaseModel):
    task: VerificationTaskDTO
    idempotent_replay: bool = False


class SubmitVerificationRequest(BaseModel):
    submitted_contacts: list[ShortText] = Field(..., min_length=1, max_length=10)
    location_photo: ShortText


class SubmitVerificationResponse(BaseModel):
    task: VerificationTaskDTO
    bonus_awarded: int = 0
    idempotent_replay: bool = False
