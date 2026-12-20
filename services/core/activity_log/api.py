from fastapi import APIRouter, Depends, Query, Request
from psycopg import Connection

from core.activity_log.repository import get_summary, list_events
from core.activity_log.schemas import (
    ActivityEventDTO,
    ActivityEventListResponse,
    ActivitySummaryResponse,
)
from core.auth.security import SessionUser, get_current_session
from core.errors import CoreError

public_router = APIRouter(prefix="/api/v1/admin/activity-events", tags=["admin-activity"])


def _require_admin(conn: Connection, user_id: int) -> None:
    row = conn.execute("SELECT rights FROM users WHERE user_id = %s", (user_id,)).fetchone()
    if not row or row["rights"] != "admin":
        raise CoreError("forbidden", "Требуются права администратора", 403)


@public_router.get("/summary", response_model=ActivitySummaryResponse)
def public_get_activity_summary(
    request: Request,
    date_from: str | None = None,
    date_to: str | None = None,
    category: str | None = None,
    session: SessionUser = Depends(get_current_session),
) -> ActivitySummaryResponse:
    with request.app.state.db_pool.connection() as conn:
        _require_admin(conn, session.user_id)
        summary = get_summary(
            conn,
            date_from=date_from,
            date_to=date_to,
            category=category,
        )
        return ActivitySummaryResponse.model_validate(summary)


@public_router.get("", response_model=ActivityEventListResponse)
def public_list_activity_events(
    request: Request,
    category: str | None = None,
    event_name: str | None = None,
    status: str | None = None,
    user_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: SessionUser = Depends(get_current_session),
) -> ActivityEventListResponse:
    with request.app.state.db_pool.connection() as conn:
        _require_admin(conn, session.user_id)
        total, rows = list_events(
            conn,
            category=category,
            event_name=event_name,
            status=status,
            user_id=user_id,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )
        return ActivityEventListResponse(
            total=total,
            items=[ActivityEventDTO.model_validate(r) for r in rows],
        )
