import json
from typing import Any

from psycopg import Connection


class PublicationRepository:
    def get_idempotency(
        self, conn: Connection, idempotency_key: str
    ) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT idempotency_key, operation, request_hash, status_code, response_body
                FROM core_idempotency
                WHERE idempotency_key = %s
                FOR UPDATE
                """,
                (idempotency_key,),
            )
            return cur.fetchone()

    def save_idempotency(
        self,
        conn: Connection,
        idempotency_key: str,
        operation: str,
        request_hash: str,
        status_code: int,
        response_body: dict[str, Any],
    ) -> None:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO core_idempotency (
                    idempotency_key, operation, request_hash, status_code, response_body
                )
                VALUES (%s, %s, %s, %s, %s::jsonb)
                """,
                (
                    idempotency_key,
                    operation,
                    request_hash,
                    status_code,
                    json.dumps(response_body, default=str),
                ),
            )

    def get_user_subscription(self, conn: Connection, user_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT user_id, subscription, date_end_subscription
                FROM users
                WHERE user_id = %s
                """,
                (user_id,),
            )
            return cur.fetchone()

    def count_user_products_today(self, conn: Connection, user_id: int) -> int:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM product
                WHERE user_id = %s AND date_publication = CURRENT_DATE
                """,
                (user_id,),
            )
            row = cur.fetchone()
            return int(row["cnt"]) if row else 0

    def insert_product(
        self,
        conn: Connection,
        *,
        user_id: int,
        name: str,
        description: str,
        category: str,
        category_two: str,
        category_three: str,
        price: int,
        photo: str,
        publication_status: str = "queued",
    ) -> dict[str, Any]:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO product (
                    user_id, name, description, category, category_two, category_three,
                    price, photo, date_publication, available, publication_status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, CURRENT_DATE, TRUE, %s)
                RETURNING id, user_id, name, description, category, category_two, category_three,
                          price, photo, date_publication, available, publication_status,
                          delivery_error, outbox_event_id, published_at
                """,
                (
                    user_id,
                    name,
                    description,
                    category,
                    category_two,
                    category_three,
                    price,
                    photo,
                    publication_status,
                ),
            )
            row = cur.fetchone()
            assert row is not None
            return row

    def set_product_outbox(
        self, conn: Connection, product_id: int, outbox_event_id: int
    ) -> dict[str, Any]:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE product
                SET outbox_event_id = %s
                WHERE id = %s
                RETURNING id, user_id, name, description, category, category_two, category_three,
                          price, photo, date_publication, available, publication_status,
                          delivery_error, outbox_event_id, published_at
                """,
                (outbox_event_id, product_id),
            )
            row = cur.fetchone()
            assert row is not None
            return row

    def get_product(self, conn: Connection, product_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, name, description, category, category_two, category_three,
                       price, photo, date_publication, available, publication_status,
                       delivery_error, outbox_event_id, published_at
                FROM product
                WHERE id = %s
                """,
                (product_id,),
            )
            return cur.fetchone()

    def list_user_products(
        self, conn: Connection, user_id: int, limit: int = 50
    ) -> list[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, name, description, category, category_two, category_three,
                       price, photo, date_publication, available, publication_status,
                       delivery_error, outbox_event_id, published_at
                FROM product
                WHERE user_id = %s
                ORDER BY id DESC
                LIMIT %s
                """,
                (user_id, limit),
            )
            return list(cur.fetchall())

    def insert_outbox(
        self,
        conn: Connection,
        *,
        event_type: str,
        aggregate_type: str,
        aggregate_id: str,
        payload: dict[str, Any],
    ) -> int:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO core_outbox (event_type, aggregate_type, aggregate_id, payload)
                VALUES (%s, %s, %s, %s::jsonb)
                RETURNING id
                """,
                (
                    event_type,
                    aggregate_type,
                    aggregate_id,
                    json.dumps(payload, default=str),
                ),
            )
            row = cur.fetchone()
            assert row is not None
            return int(row["id"])

    def claim_outbox_events(self, conn: Connection, limit: int = 10) -> list[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE core_outbox
                SET status = 'processing',
                    attempts = attempts + 1
                WHERE id IN (
                    SELECT id
                    FROM core_outbox
                    WHERE status = 'pending'
                      AND available_at <= NOW()
                      AND aggregate_type <> 'survey'
                    ORDER BY id ASC
                    LIMIT %s
                    FOR UPDATE SKIP LOCKED
                )
                RETURNING id, event_type, aggregate_type, aggregate_id, payload,
                          status, attempts, available_at, created_at, processed_at, last_error
                """,
                (limit,),
            )
            return list(cur.fetchall())

    def mark_outbox_result(
        self,
        conn: Connection,
        *,
        event_id: int,
        status: str,
        error: str | None = None,
        retry_delay_seconds: int = 60,
    ) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            if status == "published":
                cur.execute(
                    """
                    UPDATE core_outbox
                    SET status = 'done',
                        processed_at = NOW(),
                        last_error = NULL
                    WHERE id = %s
                    RETURNING id, event_type, aggregate_type, aggregate_id, payload,
                              status, attempts, available_at, created_at, processed_at, last_error
                    """,
                    (event_id,),
                )
            elif status == "pending":
                cur.execute(
                    """
                    UPDATE core_outbox
                    SET status = CASE WHEN attempts >= max_attempts THEN 'dead' ELSE 'pending' END,
                        available_at = NOW() + make_interval(secs => %s),
                        processed_at = CASE WHEN attempts >= max_attempts THEN NOW() ELSE NULL END,
                        last_error = %s
                    WHERE id = %s
                    RETURNING id, event_type, aggregate_type, aggregate_id, payload,
                              status, attempts, available_at, created_at, processed_at, last_error
                    """,
                    (retry_delay_seconds, error, event_id),
                )
            else:
                target_status = status if status in ("unhandled", "dead") else "failed"
                cur.execute(
                    """
                    UPDATE core_outbox
                    SET status = %s,
                        processed_at = NOW(),
                        last_error = %s
                    WHERE id = %s
                    RETURNING id, event_type, aggregate_type, aggregate_id, payload,
                              status, attempts, available_at, created_at, processed_at, last_error
                    """,
                    (target_status, error, event_id),
                )
            event_row = cur.fetchone()
            if event_row is None:
                return None

            if event_row["aggregate_type"] == "product":
                product_id = int(event_row["aggregate_id"])
                if event_row["status"] == "done":
                    cur.execute(
                        """
                        UPDATE product
                        SET publication_status = 'published',
                            delivery_error = NULL,
                            published_at = NOW()
                        WHERE id = %s
                        """,
                        (product_id,),
                    )
                elif event_row["status"] == "pending":
                    cur.execute(
                        """
                        UPDATE product
                        SET publication_status = 'queued',
                            delivery_error = %s
                        WHERE id = %s
                        """,
                        (error, product_id),
                    )
                else:
                    cur.execute(
                        """
                        UPDATE product
                        SET publication_status = 'failed',
                            delivery_error = %s
                        WHERE id = %s
                        """,
                        (error, product_id),
                    )
            return event_row
