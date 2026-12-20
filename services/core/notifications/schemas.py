from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

NotificationSeverity = Literal["info", "warning", "danger", "success"]


class NotificationDTO(BaseModel):
    id: int
    user_id: int
    category: str
    severity: str
    title: str
    body: str
    action_url: str | None = None
    action_label: str | None = None
    payload: dict[str, Any]
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class NotificationListResponse(BaseModel):
    total: int
    unread_count: int
    items: list[NotificationDTO]


class UnreadCountResponse(BaseModel):
    unread_count: int


class MarkReadResponse(BaseModel):
    id: int
    is_read: bool
    unread_count: int


class MarkAllReadResponse(BaseModel):
    marked_count: int
    unread_count: int


class CreateNotificationRequest(BaseModel):
    user_id: int
    category: str = Field(default="system", min_length=1, max_length=32)
    severity: NotificationSeverity = "info"
    title: str = Field(..., min_length=1, max_length=200)
    body: str = Field(..., min_length=1)
    action_url: str | None = Field(default=None, max_length=300)
    action_label: str | None = Field(default=None, max_length=100)
    payload: dict[str, Any] = Field(default_factory=dict)
