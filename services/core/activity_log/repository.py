from datetime import date, datetime
from decimal import Decimal
import json
import re
from typing import Any

from psycopg import Connection

from core.errors import CoreError

_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_date_value(value: str | date | datetime | None, *, is_end: bool) -> tuple[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return ("<= %s" if is_end else ">= %s"), value
    if isinstance(value, date):
        if is_end:
            return "< (%s::date + INTERVAL '1 day')", value.isoformat()
        return ">= %s::date", value.isoformat()

    text = value.strip()
    if not text:
        return None

    if _DATE_ONLY_RE.match(text):
        try:
            date.fromisoformat(text)
        except ValueError as exc:
            raise CoreError("invalid_date", "Некорректный формат даты", 400) from exc
        if is_end:
            return "< (%s::date + INTERVAL '1 day')", text
        return ">= %s::date", text

    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed_dt = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise CoreError("invalid_date", "Некорректный формат даты", 400) from exc
    return ("<= %s::timestamptz" if is_end else ">= %s::timestamptz"), parsed_dt.isoformat()


def _build_where_clause(
    *,
    category: str | None = None,
    event_name: str | None = None,
    status: str | None = None,
    user_id: int | None = None,
    date_from: str | date | datetime | None = None,
    date_to: str | date | datetime | None = None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if category:
        clauses.append("event_category = %s")
        params.append(category)
    if event_name:
        clauses.append("event_name = %s")
        params.append(event_name)
    if status:
        clauses.append("status = %s")
        params.append(status)
    if user_id is not None:
        clauses.append("(actor_user_id = %s OR subject_user_id = %s)")
        params.extend([user_id, user_id])

    start_filter = _parse_date_value(date_from, is_end=False)
    if start_filter is not None:
        op_sql, param = start_filter
        clauses.append(f"created_at {op_sql}")
        params.append(param)

    end_filter = _parse_date_value(date_to, is_end=True)
    if end_filter is not None:
        op_sql, param = end_filter
        clauses.append(f"created_at {op_sql}")
        params.append(param)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def insert_event(
    conn: Connection,
    *,
    event_category: str,
    event_name: str,
    status: str,
    actor_user_id: int | None = None,
    subject_user_id: int | None = None,
    amount_coins: Decimal | float | int | None = None,
    amount_rub: Decimal | float | int | None = None,
    balance_before: Decimal | float | int | None = None,
    balance_after: Decimal | float | int | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    idempotency_key: str | None = None,
    source: str = "api",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    metadata_json = json.dumps(metadata or {}, ensure_ascii=False, default=str)
    row = conn.execute(
        """
        INSERT INTO core_activity_events (
            event_category,
            event_name,
            status,
            actor_user_id,
            subject_user_id,
            amount_coins,
            amount_rub,
            balance_before,
            balance_after,
            entity_type,
            entity_id,
            idempotency_key,
            source,
            metadata
        )
        VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb
        )
        RETURNING *
        """,
        (
            event_category,
            event_name,
            status,
            actor_user_id,
            subject_user_id,
            amount_coins,
            amount_rub,
            balance_before,
            balance_after,
            entity_type,
            entity_id,
            idempotency_key,
            source,
            metadata_json,
        ),
    ).fetchone()
    assert row is not None
    return dict(row)


def list_events(
    conn: Connection,
    *,
    category: str | None = None,
    event_name: str | None = None,
    status: str | None = None,
    user_id: int | None = None,
    date_from: str | date | datetime | None = None,
    date_to: str | date | datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[dict[str, Any]]]:
    where_sql, params = _build_where_clause(
        category=category,
        event_name=event_name,
        status=status,
        user_id=user_id,
        date_from=date_from,
        date_to=date_to,
    )
    count_row = conn.execute(
        f"SELECT COUNT(*) AS total FROM core_activity_events {where_sql}",
        params,
    ).fetchone()
    total = int(count_row["total"]) if count_row else 0

    rows = conn.execute(
        f"""
        SELECT
            id,
            created_at,
            event_category,
            event_name,
            status,
            actor_user_id,
            subject_user_id,
            amount_coins,
            amount_rub,
            balance_before,
            balance_after,
            entity_type,
            entity_id,
            idempotency_key,
            source,
            metadata
        FROM core_activity_events
        {where_sql}
        ORDER BY created_at DESC, id DESC
        LIMIT %s OFFSET %s
        """,
        [*params, limit, offset],
    ).fetchall()
    return total, [dict(r) for r in rows]


def get_summary(
    conn: Connection,
    *,
    date_from: str | date | datetime | None = None,
    date_to: str | date | datetime | None = None,
    category: str | None = None,
) -> dict[str, Any]:
    where_sql, params = _build_where_clause(
        category=category,
        date_from=date_from,
        date_to=date_to,
    )

    agg_row = conn.execute(
        f"""
        SELECT
            COUNT(*) AS total_events,
            COALESCE(SUM(amount_coins) FILTER (WHERE event_name = 'topup.completed'), 0) AS topup_completed_coins,
            COALESCE(SUM(amount_rub) FILTER (WHERE event_name = 'topup.completed'), 0) AS topup_completed_rub,
            COALESCE(
                SUM(amount_coins) FILTER (
                    WHERE event_name IN ('subscription.purchased', 'subscription.extended')
                ),
                0
            ) AS subscription_coins,
            COALESCE(SUM(amount_coins) FILTER (WHERE event_name = 'withdrawal.approved'), 0) AS withdrawal_approved_coins,
            COALESCE(SUM(amount_coins) FILTER (WHERE event_name = 'withdrawal.requested'), 0) AS withdrawal_pending_coins
        FROM core_activity_events
        {where_sql}
        """,
        params,
    ).fetchone()

    category_rows = conn.execute(
        f"""
        SELECT event_category, COUNT(*) AS cnt
        FROM core_activity_events
        {where_sql}
        GROUP BY event_category
        """,
        params,
    ).fetchall()

    status_rows = conn.execute(
        f"""
        SELECT status, COUNT(*) AS cnt
        FROM core_activity_events
        {where_sql}
        GROUP BY status
        """,
        params,
    ).fetchall()

    rejection_where = (
        f"{where_sql} AND status = 'rejected'"
        if where_sql
        else "WHERE status = 'rejected'"
    )
    rejection_rows = conn.execute(
        f"""
        SELECT
            COALESCE(NULLIF(metadata->>'reason', ''), 'unknown') AS reason,
            COUNT(*) AS cnt
        FROM core_activity_events
        {rejection_where}
        GROUP BY reason
        """,
        params,
    ).fetchall()

    return {
        "total_events": int(agg_row["total_events"]) if agg_row else 0,
        "by_category": {str(r["event_category"]): int(r["cnt"]) for r in category_rows},
        "by_status": {str(r["status"]): int(r["cnt"]) for r in status_rows},
        "rejections_by_reason": {str(r["reason"]): int(r["cnt"]) for r in rejection_rows},
        "topup_completed_coins": float(agg_row["topup_completed_coins"]) if agg_row else 0.0,
        "topup_completed_rub": float(agg_row["topup_completed_rub"]) if agg_row else 0.0,
        "subscription_coins": float(agg_row["subscription_coins"]) if agg_row else 0.0,
        "withdrawal_approved_coins": float(agg_row["withdrawal_approved_coins"]) if agg_row else 0.0,
        "withdrawal_pending_coins": float(agg_row["withdrawal_pending_coins"]) if agg_row else 0.0,
    }
