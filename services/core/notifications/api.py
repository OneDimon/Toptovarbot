from fastapi import APIRouter, Depends, Query, Request

from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.notifications.operations import (
    create_user_notification,
    get_user_unread_count,
    list_user_notifications,
    mark_all_user_notifications_read,
    mark_user_notification_read,
)
from core.notifications.schemas import (
    CreateNotificationRequest,
    MarkAllReadResponse,
    MarkReadResponse,
    NotificationDTO,
    NotificationListResponse,
    UnreadCountResponse,
)

public_router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])
internal_router = APIRouter(
    prefix="/internal/v1/notifications",
    tags=["notifications"],
    dependencies=[Depends(require_service_token)],
)


@public_router.get("", response_model=NotificationListResponse)
def public_list_notifications(
    request: Request,
    category: str | None = None,
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: SessionUser = Depends(get_current_session),
) -> NotificationListResponse:
    with request.app.state.db_pool.connection() as conn:
        return list_user_notifications(
            conn,
            session.user_id,
            category=category,
            unread_only=unread_only,
            limit=limit,
            offset=offset,
        )


@public_router.get("/unread-count", response_model=UnreadCountResponse)
def public_get_unread_count(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> UnreadCountResponse:
    with request.app.state.db_pool.connection() as conn:
        return get_user_unread_count(conn, session.user_id)


@public_router.post(
    "/read-all",
    response_model=MarkAllReadResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_mark_all_read(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> MarkAllReadResponse:
    with request.app.state.db_pool.connection() as conn:
        return mark_all_user_notifications_read(conn, session.user_id)


@public_router.post(
    "/{notification_id}/read",
    response_model=MarkReadResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_mark_read(
    notification_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> MarkReadResponse:
    with request.app.state.db_pool.connection() as conn:
        return mark_user_notification_read(conn, session.user_id, notification_id)


@internal_router.post("", status_code=201, response_model=NotificationDTO)
def internal_create_notification(
    payload: CreateNotificationRequest,
    request: Request,
) -> NotificationDTO:
    with request.app.state.db_pool.connection() as conn:
        return create_user_notification(
            conn,
            user_id=payload.user_id,
            category=payload.category,
            severity=payload.severity,
            title=payload.title,
            body=payload.body,
            action_url=payload.action_url,
            action_label=payload.action_label,
            payload=payload.payload,
        )
