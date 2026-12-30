from datetime import date, datetime
import json
from typing import Any

import psycopg
from psycopg.rows import dict_row



def insert_survey(
    conn: psycopg.Connection[Any],
    *,
    buyer_id: int,
    category_id: int | None,
    category_name: str | None,
    product_name: str,
    photo_url: str | None,
    status: str,
    result_hash: str,
    now: datetime,
    scheduled_at: datetime | None = None,
    queued_seller_ids: list[int] | None = None,
) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO core_surveys (
                buyer_id, category_id, category_name, product_name,
                photo_url, status, result_hash, created_at, updated_at, scheduled_at, queued_seller_ids
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                buyer_id,
                category_id,
                category_name,
                product_name,
                photo_url,
                status,
                result_hash,
                now,
                now,
                scheduled_at,
                queued_seller_ids,
            ),
        )
        return dict(cur.fetchone())


def find_active_duplicate_survey(
    conn: psycopg.Connection[Any],
    *,
    buyer_id: int,
    category_id: int | None,
    product_name: str,
) -> dict[str, Any] | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT * FROM core_surveys
            WHERE buyer_id = %s
              AND category_id IS NOT DISTINCT FROM %s
              AND product_name = %s
              AND status IN ('draft', 'active', 'queued')
            ORDER BY id DESC
            LIMIT 1
            """,
            (buyer_id, category_id, product_name),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def get_survey_by_id(
    conn: psycopg.Connection[Any],
    survey_id: int,
    *,
    for_update: bool = False,
) -> dict[str, Any] | None:
    with conn.cursor(row_factory=dict_row) as cur:
        lock_clause = " FOR UPDATE" if for_update else ""
        cur.execute("SELECT * FROM core_surveys WHERE id = %s" + lock_clause, (survey_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def get_survey_by_hash(
    conn: psycopg.Connection[Any],
    result_hash: str,
) -> dict[str, Any] | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM core_surveys WHERE result_hash = %s", (result_hash,))
        row = cur.fetchone()
        return dict(row) if row else None


def update_survey_status(
    conn: psycopg.Connection[Any],
    *,
    survey_id: int,
    status: str,
    now: datetime,
) -> dict[str, Any] | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE core_surveys
            SET status = %s, updated_at = %s
            WHERE id = %s
            RETURNING *
            """,
            (status, now, survey_id),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def lock_survey_creation(conn: psycopg.Connection[Any], buyer_id: int) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"survey:{buyer_id}",))


def lock_due_surveys(
    conn: psycopg.Connection[Any], *, now: datetime, limit: int, preferred_ids: list[int]
) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT * FROM core_surveys
            WHERE status = 'queued' AND scheduled_at <= %s
              AND NOT EXISTS (
                  SELECT 1 FROM core_survey_search_jobs j WHERE j.survey_id = core_surveys.id
              )
            ORDER BY scheduled_at, (id = ANY(%s::bigint[])) DESC, id
            LIMIT %s FOR UPDATE SKIP LOCKED
            """,
            (now, preferred_ids, limit),
        )
        return [dict(row) for row in cur.fetchall()]


def mark_dispatched(conn: psycopg.Connection[Any], survey_id: int, now: datetime) -> None:
    conn.execute(
        """
        UPDATE core_surveys
        SET status = 'active', dispatched_at = %s, updated_at = %s, queued_seller_ids = NULL
        WHERE id = %s
        """,
        (now, now, survey_id),
    )


def finished_queue_entries(conn: psycopg.Connection[Any], ids: list[int]) -> list[int]:
    if not ids:
        return []
    queued = conn.execute(
        "SELECT id FROM core_surveys WHERE status = 'queued' AND id = ANY(%s::bigint[])",
        (ids,),
    ).fetchall()
    queued_ids = {row["id"] for row in queued}
    return [survey_id for survey_id in ids if survey_id not in queued_ids]


def find_matching_sellers(
    conn: psycopg.Connection[Any],
    *,
    category_id: int | None,
    buyer_id: int,
    explicit_seller_ids: list[int],
    product_name: str = "",
    category_name: str | None = None,
) -> list[int]:
    if explicit_seller_ids:
        return sorted({int(sid) for sid in explicit_seller_ids if int(sid) != buyer_id})
    from core.embeddings.search import find_sellers_by_vectors

    return find_sellers_by_vectors(
        conn,
        buyer_id=buyer_id,
        product_name=product_name,
        category_id=category_id,
        category_name=category_name,
    )


def create_assignments(
    conn: psycopg.Connection[Any],
    *,
    survey_id: int,
    seller_ids: list[int],
    now: datetime,
) -> int:
    if not seller_ids:
        return 0
    inserted = 0
    with conn.cursor() as cur:
        for seller_id in seller_ids:
            cur.execute(
                """
                INSERT INTO core_survey_assignments (survey_id, seller_id, status, created_at)
                VALUES (%s, %s, 'pending', %s)
                ON CONFLICT (survey_id, seller_id) DO NOTHING
                """,
                (survey_id, seller_id, now),
            )
            inserted += cur.rowcount
    return inserted


def count_assignments(conn: psycopg.Connection[Any], survey_id: int) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS cnt FROM core_survey_assignments WHERE survey_id = %s",
            (survey_id,),
        )
        return int(cur.fetchone()["cnt"])


def get_assignment_by_id(
    conn: psycopg.Connection[Any],
    assignment_id: int,
) -> dict[str, Any] | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT * FROM core_survey_assignments WHERE id = %s",
            (assignment_id,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def list_seller_assignments(
    conn: psycopg.Connection[Any],
    *,
    seller_id: int,
    status: str | None = None,
) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        if status:
            cur.execute(
                """
                SELECT a.id AS assignment_id, a.survey_id, a.seller_id, a.status,
                       a.created_at, s.category_id, s.category_name, s.product_name, s.photo_url,
                       COALESCE(s.dispatched_at, s.created_at) AS survey_created_at, s.final_notified_at
                FROM core_survey_assignments a
                JOIN core_surveys s ON s.id = a.survey_id
                WHERE a.seller_id = %s AND a.status = %s AND s.status = 'active'
                ORDER BY a.id DESC
                """,
                (seller_id, status),
            )
        else:
            cur.execute(
                """
                SELECT a.id AS assignment_id, a.survey_id, a.seller_id, a.status,
                       a.created_at, s.category_id, s.category_name, s.product_name, s.photo_url,
                       COALESCE(s.dispatched_at, s.created_at) AS survey_created_at, s.final_notified_at
                FROM core_survey_assignments a
                JOIN core_surveys s ON s.id = a.survey_id
                WHERE a.seller_id = %s AND s.status = 'active'
                ORDER BY a.id DESC
                """,
                (seller_id,),
            )
        return [dict(r) for r in cur.fetchall()]


def count_active_pending_assignments(
    conn: psycopg.Connection[Any],
    *,
    seller_id: int,
    min_created_at: datetime,
) -> int:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM core_survey_assignments a
            JOIN core_surveys s ON s.id = a.survey_id
            WHERE a.seller_id = %s
              AND a.status = 'pending'
              AND s.status = 'active'
              AND s.final_notified_at IS NULL
              AND COALESCE(s.dispatched_at, s.created_at) > %s
            """,
            (seller_id, min_created_at),
        )
        row = cur.fetchone()
        return int(row["cnt"]) if row else 0


def upsert_seller_response(
    conn: psycopg.Connection[Any],
    *,
    survey_id: int,
    assignment_id: int,
    seller_id: int,
    response_type: str,
    price: float | None,
    quantity: int | None,
    photo_url: str | None,
    analogs: list[dict[str, Any]] | None,
    wait_days: int | None,
    comment: str | None,
    now: datetime,
    from_cache: bool = False,
    expected_on: date | None = None,
) -> dict[str, Any]:
    analogs_json = json.dumps(analogs) if analogs is not None else None
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO core_survey_responses (
                survey_id, assignment_id, seller_id, response_type,
                price, quantity, photo_url, analogs, wait_days, comment, created_at,
                updated_at, from_cache, expected_on
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (assignment_id) DO UPDATE SET
                response_type = EXCLUDED.response_type,
                price = EXCLUDED.price,
                quantity = EXCLUDED.quantity,
                photo_url = EXCLUDED.photo_url,
                analogs = EXCLUDED.analogs,
                wait_days = EXCLUDED.wait_days,
                comment = EXCLUDED.comment,
                updated_at = EXCLUDED.updated_at,
                from_cache = EXCLUDED.from_cache,
                expected_on = EXCLUDED.expected_on
            RETURNING *
            """,
            (
                survey_id,
                assignment_id,
                seller_id,
                response_type,
                price,
                quantity,
                photo_url,
                analogs_json,
                wait_days,
                comment,
                now,
                now,
                from_cache,
                expected_on,
            ),
        )
        row = dict(cur.fetchone())
        cur.execute(
            "UPDATE core_survey_assignments SET status = 'answered' WHERE id = %s",
            (assignment_id,),
        )
        return row


def recent_seller_responses(
    conn: psycopg.Connection[Any], survey: dict[str, Any], seller_ids: list[int], after: datetime
) -> dict[int, dict[str, Any]]:
    if survey["category_id"] is None or not seller_ids:
        return {}
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (r.seller_id) r.seller_id, r.response_type, r.wait_days,
                   r.expected_on, COALESCE(r.updated_at, r.created_at) AS answered_at
            FROM core_survey_responses r
            JOIN core_surveys s ON s.id = r.survey_id
            LEFT JOIN core_survey_cache_invalidations i
                   ON i.seller_id = r.seller_id AND i.category_id = s.category_id
                   AND i.product_name = lower(btrim(s.product_name) COLLATE "und-x-icu")
            WHERE r.seller_id = ANY(%s::bigint[])
              AND NOT r.from_cache
              AND s.category_id = %s
              AND lower(btrim(s.product_name) COLLATE "und-x-icu") = lower(btrim(%s) COLLATE "und-x-icu")
              AND COALESCE(r.updated_at, r.created_at) > %s
              AND (i.invalidated_at IS NULL OR COALESCE(r.updated_at, r.created_at) > i.invalidated_at)
            ORDER BY r.seller_id, COALESCE(r.updated_at, r.created_at) DESC, r.id DESC
            """,
            (seller_ids, survey["category_id"], survey["product_name"], after),
        )
        return {row["seller_id"]: dict(row) for row in cur.fetchall()}


def invalidate_product_response_cache(conn: psycopg.Connection[Any], product: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO core_survey_cache_invalidations (seller_id, category_id, product_name, invalidated_at)
        SELECT %s, c.id, lower(btrim(%s) COLLATE "und-x-icu"), clock_timestamp()
        FROM categories_product c
        WHERE c.category_one = %s
          AND (%s = '' OR c.category_two = %s)
          AND (%s = '' OR c.category_three = %s)
        ON CONFLICT (seller_id, category_id, product_name) DO UPDATE
        SET invalidated_at = GREATEST(
            core_survey_cache_invalidations.invalidated_at, EXCLUDED.invalidated_at
        )
        """,
        (product["user_id"], product["name"], product["category"],
         product["category_two"], product["category_two"], product["category_three"], product["category_three"]),
    )


def list_survey_responses(
    conn: psycopg.Connection[Any],
    survey_id: int,
) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT r.*,
                   u.name AS seller_name,
                   u.organization AS seller_organization,
                   loc.name_of_place AS seller_market,
                   loc.address AS seller_address
            FROM core_survey_responses r
            LEFT JOIN users u ON u.user_id = r.seller_id
            LEFT JOIN LATERAL (
                SELECT name_of_place, address
                FROM location l
                WHERE l.user_id = r.seller_id
                ORDER BY l.id DESC
                LIMIT 1
            ) loc ON TRUE
            WHERE r.survey_id = %s
            ORDER BY r.id ASC
            """,
            (survey_id,),
        )
        return [dict(r) for r in cur.fetchall()]


def enqueue_outbox_event(
    conn: psycopg.Connection[Any],
    *,
    event_type: str,
    aggregate_id: str,
    payload: dict[str, Any],
    available_at: datetime,
    now: datetime,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO core_outbox (
                event_type, aggregate_type, aggregate_id, payload,
                status, attempts, available_at, created_at
            )
            VALUES (%s, 'survey', %s, %s::jsonb, 'pending', 0, %s, %s)
            """,
            (event_type, aggregate_id, json.dumps(payload), available_at, now),
        )


def fetch_due_survey_outbox(
    conn: psycopg.Connection[Any],
    *,
    now: datetime,
) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT * FROM core_outbox
            WHERE status = 'pending'
              AND aggregate_type = 'survey'
              AND event_type IN ('survey.intermediate_results', 'survey.final_results')
              AND available_at <= %s
            ORDER BY available_at ASC, id ASC
            FOR UPDATE SKIP LOCKED
            """,
            (now,),
        )
        return [dict(r) for r in cur.fetchall()]


def mark_outbox_processed(
    conn: psycopg.Connection[Any],
    *,
    outbox_id: int,
    now: datetime,
) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE core_outbox
            SET status = 'processed', processed_at = %s, attempts = attempts + 1
            WHERE id = %s
            """,
            (now, outbox_id),
        )


def mark_survey_notified(
    conn: psycopg.Connection[Any],
    *,
    survey_id: int,
    kind: str,
    now: datetime,
) -> None:
    with conn.cursor() as cur:
        if kind == "intermediate":
            cur.execute(
                """
                UPDATE core_surveys
                SET intermediate_notified_at = %s, updated_at = %s
                WHERE id = %s
                """,
                (now, now, survey_id),
            )
        elif kind == "final":
            cur.execute(
                """
                UPDATE core_surveys
                SET final_notified_at = %s,
                    status = CASE WHEN status = 'active' THEN 'completed' ELSE status END,
                    updated_at = %s
                WHERE id = %s
                """,
                (now, now, survey_id),
            )


def list_buyer_surveys(
    conn: psycopg.Connection[Any],
    *,
    buyer_id: int,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[dict[str, Any]]]:
    where_sql = "WHERE s.buyer_id = %s"
    params: list[Any] = [buyer_id]
    clean_status = (status or "").strip()
    if clean_status and clean_status != "all":
        where_sql += " AND s.status = %s"
        params.append(clean_status)

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"SELECT COUNT(*) AS cnt FROM core_surveys s {where_sql}",
            tuple(params),
        )
        total = int(cur.fetchone()["cnt"])
        cur.execute(
            f"""
            SELECT s.id, s.category_id, s.category_name, s.product_name, s.photo_url,
                   s.status, s.result_hash, s.created_at, s.final_notified_at,
                   s.scheduled_at, s.dispatched_at,
                   (SELECT COUNT(*) FROM core_survey_assignments a WHERE a.survey_id = s.id) AS assigned_sellers_count,
                   (SELECT COUNT(*) FROM core_survey_responses r WHERE r.survey_id = s.id) AS answered_count
            FROM core_surveys s
            {where_sql}
            ORDER BY s.id DESC
            LIMIT %s OFFSET %s
            """,
            (*params, limit, offset),
        )
        rows = cur.fetchall()
    return total, [dict(r) for r in rows]
