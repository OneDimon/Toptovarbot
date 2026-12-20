from typing import Any

from psycopg import Connection

from core.errors import CoreError
from core.notifications.repository import (
    count_unread,
    insert_notification,
    list_notifications,
    mark_all_read,
    mark_read,
)
from core.notifications.schemas import (
    MarkAllReadResponse,
    MarkReadResponse,
    NotificationDTO,
    NotificationListResponse,
    UnreadCountResponse,
)

_ALLOWED_SEVERITIES = {"info", "warning", "danger", "success"}


def _validate_action_url(action_url: str | None) -> str | None:
    if action_url is None:
        return None
    stripped = action_url.strip()
    if not stripped:
        return None
    if not stripped.startswith("/") or stripped.startswith("//"):
        raise CoreError("invalid_action_url", "Invalid action_url", 422)
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in stripped):
        raise CoreError("invalid_action_url", "Invalid action_url", 422)
    return stripped


def create_user_notification(
    conn: Connection,
    *,
    user_id: int,
    title: str,
    body: str,
    category: str = "system",
    severity: str = "info",
    action_url: str | None = None,
    action_label: str | None = None,
    payload: dict[str, Any] | None = None,
) -> NotificationDTO:
    clean_category = (category or "").strip() or "system"
    if len(clean_category) > 32:
        raise CoreError("invalid_category", "Invalid notification category", 422)

    clean_severity = (severity or "info").strip()
    if clean_severity not in _ALLOWED_SEVERITIES:
        raise CoreError("invalid_severity", "Invalid notification severity", 422)

    clean_title = (title or "").strip()
    if not clean_title or len(clean_title) > 200:
        raise CoreError("invalid_title", "Invalid notification title", 422)

    clean_body = (body or "").strip()
    if not clean_body:
        raise CoreError("invalid_body", "Invalid notification body", 422)

    clean_action_url = _validate_action_url(action_url)
    clean_action_label = action_label.strip() if action_label is not None else None
    if clean_action_label == "":
        clean_action_label = None
    if clean_action_label is not None and len(clean_action_label) > 100:
        raise CoreError("invalid_action_label", "Invalid notification action_label", 422)

    with conn.transaction():
        row = insert_notification(
            conn,
            user_id=user_id,
            category=clean_category,
            severity=clean_severity,
            title=clean_title,
            body=clean_body,
            action_url=clean_action_url,
            action_label=clean_action_label,
            payload=payload or {},
        )
    return NotificationDTO.model_validate(row)


def list_user_notifications(
    conn: Connection,
    user_id: int,
    *,
    category: str | None = None,
    unread_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> NotificationListResponse:
    total, rows = list_notifications(
        conn,
        user_id,
        category=category,
        unread_only=unread_only,
        limit=limit,
        offset=offset,
    )
    unread_count = count_unread(conn, user_id)
    return NotificationListResponse(
        total=total,
        unread_count=unread_count,
        items=[NotificationDTO.model_validate(row) for row in rows],
    )


def get_user_unread_count(conn: Connection, user_id: int) -> UnreadCountResponse:
    return UnreadCountResponse(unread_count=count_unread(conn, user_id))


def mark_user_notification_read(
    conn: Connection,
    user_id: int,
    notification_id: int,
) -> MarkReadResponse:
    with conn.transaction():
        row = mark_read(conn, user_id, notification_id)
        if row is None:
            raise CoreError("notification_not_found", "Notification not found", 404)
        unread_count = count_unread(conn, user_id)
    return MarkReadResponse(
        id=int(row["id"]),
        is_read=bool(row["is_read"]),
        unread_count=unread_count,
    )


def mark_all_user_notifications_read(
    conn: Connection,
    user_id: int,
) -> MarkAllReadResponse:
    with conn.transaction():
        marked_count = mark_all_read(conn, user_id)
        unread_count = count_unread(conn, user_id)
    return MarkAllReadResponse(
        marked_count=marked_count,
        unread_count=unread_count,
    )
