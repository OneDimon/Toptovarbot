import json
from typing import Any

from psycopg import Connection

_SELECT_COLUMNS = """
    id,
    user_id,
    category,
    severity,
    title,
    body,
    action_url,
    action_label,
    payload,
    is_read,
    read_at,
    created_at
"""


def insert_notification(
    conn: Connection,
    *,
    user_id: int,
    category: str = "system",
    severity: str = "info",
    title: str,
    body: str,
    action_url: str | None = None,
    action_label: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload_json = json.dumps(payload or {}, ensure_ascii=False, default=str)
    row = conn.execute(
        f"""
        INSERT INTO user_notifications (
            user_id,
            category,
            severity,
            title,
            body,
            action_url,
            action_label,
            payload
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        RETURNING {_SELECT_COLUMNS}
        """,
        (
            user_id,
            category,
            severity,
            title,
            body,
            action_url,
            action_label,
            payload_json,
        ),
    ).fetchone()
    assert row is not None
    return dict(row)


def list_notifications(
    conn: Connection,
    user_id: int,
    *,
    category: str | None = None,
    unread_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[dict[str, Any]]]:
    clauses: list[str] = ["user_id = %s"]
    params: list[Any] = [user_id]

    if category is not None and category.strip():
        clauses.append("category = %s")
        params.append(category.strip())
    if unread_only:
        clauses.append("is_read = FALSE")

    where_sql = " AND ".join(clauses)

    count_row = conn.execute(
        f"SELECT COUNT(*) AS total FROM user_notifications WHERE {where_sql}",
        params,
    ).fetchone()
    total = int(count_row["total"]) if count_row else 0

    rows = conn.execute(
        f"""
        SELECT {_SELECT_COLUMNS}
        FROM user_notifications
        WHERE {where_sql}
        ORDER BY created_at DESC, id DESC
        LIMIT %s OFFSET %s
        """,
        [*params, limit, offset],
    ).fetchall()
    return total, [dict(r) for r in rows]


def count_unread(conn: Connection, user_id: int) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS total
        FROM user_notifications
        WHERE user_id = %s AND is_read = FALSE
        """,
        (user_id,),
    ).fetchone()
    return int(row["total"]) if row else 0


def mark_read(
    conn: Connection,
    user_id: int,
    notification_id: int,
) -> dict[str, Any] | None:
    row = conn.execute(
        f"""
        WITH updated AS (
            UPDATE user_notifications
            SET is_read = TRUE,
                read_at = COALESCE(read_at, NOW())
            WHERE id = %s AND user_id = %s AND is_read = FALSE
            RETURNING {_SELECT_COLUMNS}
        )
        SELECT * FROM updated
        UNION ALL
        SELECT {_SELECT_COLUMNS}
        FROM user_notifications
        WHERE id = %s AND user_id = %s AND NOT EXISTS (SELECT 1 FROM updated)
        LIMIT 1
        """,
        (notification_id, user_id, notification_id, user_id),
    ).fetchone()
    return dict(row) if row is not None else None


def mark_all_read(conn: Connection, user_id: int) -> int:
    rows = conn.execute(
        """
        UPDATE user_notifications
        SET is_read = TRUE,
            read_at = COALESCE(read_at, NOW())
        WHERE user_id = %s AND is_read = FALSE
        RETURNING id
        """,
        (user_id,),
    ).fetchall()
    return len(rows)
