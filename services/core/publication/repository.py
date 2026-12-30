import json
from typing import Any
from uuid import UUID

from psycopg import Connection

DEFAULT_FEED_MARKETS: tuple[str, ...] = (
    "р-к Садовод",
    "ТЯК Москва",
    "р-к Южные ворота",
    "Апрашка",
    "Северные ворота",
    "Бывш. гостиница Хмельницкий",
    "Поставщики из Китая",
)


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
        quantity: int | None = None,
        photo: str,
        publication_status: str = "queued",
    ) -> dict[str, Any]:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO product (
                    user_id, name, description, category, category_two, category_three,
                    price, quantity, photo, date_publication, available, publication_status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, CURRENT_DATE, TRUE, %s)
                RETURNING id, user_id, name, description, category, category_two, category_three,
                          price, quantity, photo, date_publication, available, publication_status,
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
                    quantity,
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
                          price, quantity, photo, date_publication, available, publication_status,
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
                       price, quantity, photo, date_publication, available, publication_status,
                       delivery_error, outbox_event_id, published_at
                FROM product
                WHERE id = %s
                """,
                (product_id,),
            )
            return cur.fetchone()

    def lock_product(self, conn: Connection, product_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute("SELECT id, user_id, name, description, category, category_two, category_three, price, quantity, photo, date_publication, available, publication_status, delivery_error, outbox_event_id, published_at FROM product WHERE id = %s FOR UPDATE", (product_id,))
            return cur.fetchone()

    def find_duplicate(self, conn: Connection, user_id: int, payload: Any, photo: str) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT p.id, p.name FROM product p
                LEFT JOIN core_media old_media ON p.photo = '/api/v1/products/photos/' || old_media.id::text
                LEFT JOIN core_media new_media ON %s = '/api/v1/products/photos/' || new_media.id::text
                WHERE p.user_id = %s
                  AND lower(btrim(p.name) COLLATE "und-x-icu") = lower(btrim(%s) COLLATE "und-x-icu")
                  AND p.category = %s AND p.category_two = %s AND p.category_three = %s
                  AND btrim(p.description) = btrim(%s) AND p.price = %s
                  AND p.quantity IS NOT DISTINCT FROM %s
                  AND (p.photo = %s OR (old_media.sha256 IS NOT NULL AND old_media.sha256 = new_media.sha256))
                ORDER BY p.id DESC LIMIT 1
            """, (photo, user_id, payload.name, payload.category, payload.category_two, payload.category_three,
                  payload.description, payload.price, payload.quantity, photo))
            return cur.fetchone()

    def update_availability(self, conn: Connection, product_id: int, available: bool, price: int | None, quantity: int | None, republish: bool) -> dict[str, Any]:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE product SET available = %s, price = COALESCE(%s, price),
                    quantity = COALESCE(%s, quantity),
                    date_publication = CASE WHEN %s THEN CURRENT_DATE ELSE date_publication END,
                    publication_status = CASE WHEN %s THEN 'queued' ELSE publication_status END,
                    delivery_error = CASE WHEN %s THEN NULL ELSE delivery_error END,
                    published_at = CASE WHEN %s THEN NULL ELSE published_at END
                WHERE id = %s
                RETURNING id, user_id, name, description, category, category_two, category_three,
                    price, quantity, photo, date_publication, available, publication_status,
                    delivery_error, outbox_event_id, published_at
            """, (available, price, quantity, republish, republish, republish, republish, product_id))
            return cur.fetchone()

    def list_user_products(
        self, conn: Connection, user_id: int, limit: int = 50, q: str = ""
    ) -> list[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, name, description, category, category_two, category_three,
                       price, quantity, photo, date_publication, available, publication_status,
                       delivery_error, outbox_event_id, published_at
                FROM product
                WHERE user_id = %s AND name ILIKE %s
                ORDER BY id DESC
                LIMIT %s
                """,
                (user_id, f"%{q.strip()}%", limit),
            )
            return list(cur.fetchall())

    def get_product_media(
        self, conn: Connection, media_id: UUID
    ) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT storage_key, content_type
                FROM core_media
                WHERE id = %s
                  AND starts_with(storage_key, 'product/')
                """,
                (media_id,),
            )
            return cur.fetchone()

    def list_feed_products(
        self,
        conn: Connection,
        *,
        cursor: int | None,
        limit: int,
        q: str,
        category: str,
        market: str,
    ) -> list[dict[str, Any]]:
        conditions = ["p.available IS TRUE"]
        params: list[Any] = []

        if cursor is not None:
            conditions.append("p.id < %s")
            params.append(cursor)

        q_clean = q.strip()
        if q_clean:
            pattern = f"%{q_clean}%"
            conditions.append(
                "(p.name ILIKE %s OR p.description ILIKE %s OR p.category ILIKE %s"
                " OR p.category_two ILIKE %s OR p.category_three ILIKE %s"
                " OR COALESCE(u.organization, '') ILIKE %s)"
            )
            params.extend([pattern, pattern, pattern, pattern, pattern, pattern])

        category_clean = category.strip()
        if category_clean:
            conditions.append(
                "(LOWER(TRIM(p.category)) = LOWER(%s)"
                " OR LOWER(TRIM(p.category_two)) = LOWER(%s)"
                " OR LOWER(TRIM(p.category_three)) = LOWER(%s))"
            )
            params.extend([category_clean, category_clean, category_clean])

        market_clean = market.strip()
        if market_clean:
            conditions.append("COALESCE(loc.name_of_place, '') ILIKE %s")
            params.append(f"%{market_clean}%")

        where_sql = " AND ".join(conditions)
        params.append(limit)

        sql = f"""
            SELECT p.id, p.user_id, p.name, p.description, p.category, p.category_two,
                   p.category_three, p.price, p.quantity, p.photo, p.date_publication, p.published_at,
                   u.organization AS seller_organization,
                   loc.name_of_place AS seller_market,
                   loc.sector, loc.building, loc.floar, loc.line, loc.place, loc.address,
                   COALESCE(rc.avg_rating, 0) AS seller_rating_avg,
                   COALESCE(rc.total_reviews, 0) AS seller_rating_count
            FROM product p
            LEFT JOIN users u ON u.user_id = p.user_id
            LEFT JOIN user_rating_cache rc ON rc.user_id = p.user_id
            LEFT JOIN LATERAL (
                SELECT name_of_place, sector, building, floar, line, place, address
                FROM location l
                WHERE l.user_id = p.user_id
                ORDER BY l.id DESC
                LIMIT 1
            ) loc ON TRUE
            WHERE {where_sql}
            ORDER BY p.id DESC
            LIMIT %s
        """
        with conn.cursor() as cur:
            cur.execute(sql, tuple(params))
            return list(cur.fetchall())

    def list_feed_facets(self, conn: Connection) -> tuple[list[str], list[str]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT TRIM(p.category) AS val
                FROM product p
                WHERE p.available IS TRUE
                  AND p.category IS NOT NULL
                  AND TRIM(p.category) <> ''
                ORDER BY val ASC
                LIMIT 100
                """
            )
            categories = [str(row["val"]) for row in cur.fetchall()]

            cur.execute(
                """
                SELECT DISTINCT TRIM(loc.name_of_place) AS val
                FROM product p
                LEFT JOIN LATERAL (
                    SELECT name_of_place
                    FROM location l
                    WHERE l.user_id = p.user_id
                    ORDER BY l.id DESC
                    LIMIT 1
                ) loc ON TRUE
                WHERE p.available IS TRUE
                  AND loc.name_of_place IS NOT NULL
                  AND TRIM(loc.name_of_place) <> ''
                UNION
                SELECT DISTINCT TRIM(name_of_place) AS val
                FROM location_loader
                WHERE name_of_place IS NOT NULL
                  AND TRIM(name_of_place) <> ''
                ORDER BY val ASC
                LIMIT 200
                """
            )
            db_markets = [str(row["val"]).strip() for row in cur.fetchall() if str(row["val"]).strip()]

        seen: dict[str, str] = {}
        for mkt in DEFAULT_FEED_MARKETS:
            seen[mkt.casefold()] = mkt
        for mkt in db_markets:
            key = mkt.casefold()
            if key not in seen:
                seen[key] = mkt
        markets = sorted(seen.values(), key=lambda s: (s.casefold(), s))

        return categories, markets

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
                      AND event_type NOT IN ('survey.intermediate_results', 'survey.final_results')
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
