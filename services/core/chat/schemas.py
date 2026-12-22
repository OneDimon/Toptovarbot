from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class OpenDirectChatRequest(BaseModel):
    seller_id: int = Field(..., gt=0)


class SendChatMessageRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def validate_body(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Сообщение не может быть пустым")
        if len(cleaned) > 2000:
            raise ValueError("Сообщение слишком длинное (макс. 2000 символов)")
        return cleaned


class ChatRoomDTO(BaseModel):
    id: int
    room_type: Literal["community", "direct"]
    title: str
    subtitle: str = ""
    buyer_id: int | None = None
    seller_id: int | None = None
    counterparty_user_id: int | None = None
    counterparty_name: str | None = None
    last_message_body: str | None = None
    last_message_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ChatMessageDTO(BaseModel):
    id: int
    room_id: int
    sender_id: int
    sender_name: str
    body: str
    created_at: datetime
    is_mine: bool = False


class ChatRoomListResponse(BaseModel):
    community: ChatRoomDTO
    direct: list[ChatRoomDTO] = Field(default_factory=list)


class ChatMessagesResponse(BaseModel):
    room: ChatRoomDTO
    items: list[ChatMessageDTO] = Field(default_factory=list)
    next_before_id: int | None = None
    has_more: bool = False


class SendChatMessageResponse(BaseModel):
    message: ChatMessageDTO
    idempotent_replay: bool = False
