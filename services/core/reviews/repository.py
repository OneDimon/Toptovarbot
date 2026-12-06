from typing import Any

from psycopg import Connection


class ReviewsRepository:
    def get_idempotency(self, conn: Connection, scoped_key: str) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT idempotency_key, operation, request_hash, status_code, response_body
                FROM core_idempotency
                WHERE idempotency_key = %s
                FOR UPDATE
                """,
                (scoped_key,),
            )
            return cur.fetchone()

    def save_idempotency(
        self,
        conn: Connection,
        scoped_key: str,
        operation: str,
        request_hash: str,
        status_code: int,
        response_body: dict[str, Any],
    ) -> None:
        import json

        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO core_idempotency (idempotency_key, operation, request_hash, status_code, response_body)
                VALUES (%s, %s, %s, %s, %s::jsonb)
                """,
                (scoped_key, operation, request_hash, status_code, json.dumps(response_body, default=str)),
            )

    def get_delivery_order(self, conn: Connection, order_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, buyer_id, loader_id, seller_id, status FROM delivery_order WHERE id = %s",
                (order_id,),
            )
            return cur.fetchone()

    def get_survey_interaction(self, conn: Connection, ref_id: int, author_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT a.id AS assignment_id, s.buyer_id, a.seller_id
                FROM core_survey_assignments a
                JOIN core_surveys s ON s.id = a.survey_id
                WHERE a.id = %s OR (s.id = %s AND s.buyer_id = %s)
                ORDER BY a.id ASC
                LIMIT 1
                """,
                (ref_id, ref_id, author_id),
            )
            row = cur.fetchone()
            if row is not None:
                return row
            cur.execute(
                """
                SELECT id AS assignment_id, id_buyer AS buyer_id, id_seller AS seller_id
                FROM request_response_seller
                WHERE id = %s
                LIMIT 1
                """,
                (ref_id,),
            )
            return cur.fetchone()

    def insert_review(
        self,
        conn: Connection,
        *,
        author_id: int,
        target_id: int,
        rating: int,
        review_text: str | None,
        interaction_type: str,
        interaction_ref: int,
        target_role: str,
    ) -> dict[str, Any]:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_reviews (
                    author_id, target_id, rating, review_text,
                    interaction_type, interaction_ref, target_role, is_verified
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
                RETURNING id, author_id, target_id, rating, review_text,
                          interaction_type, interaction_ref, target_role, is_verified, created_at
                """,
                (author_id, target_id, rating, review_text, interaction_type, interaction_ref, target_role),
            )
            row = cur.fetchone()
            assert row is not None
            cur.execute("SELECT name FROM users WHERE user_id = %s", (author_id,))
            author = cur.fetchone()
            row["author_name"] = author["name"] if author else None
            return row

    def recalculate_rating_cache(self, conn: Connection, target_id: int) -> None:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_rating_cache (
                    user_id, avg_rating, total_reviews, positive_count, negative_count,
                    as_seller_avg, as_buyer_avg, as_loader_avg, updated_at
                )
                SELECT
                    %s,
                    COALESCE(ROUND(AVG(rating)::numeric, 2), 0),
                    COUNT(*),
                    COUNT(*) FILTER (WHERE rating >= 4),
                    COUNT(*) FILTER (WHERE rating <= 2),
                    ROUND(AVG(rating) FILTER (WHERE target_role = 'seller')::numeric, 2),
                    ROUND(AVG(rating) FILTER (WHERE target_role = 'buyer')::numeric, 2),
                    ROUND(AVG(rating) FILTER (WHERE target_role = 'loader')::numeric, 2),
                    NOW()
                FROM user_reviews
                WHERE target_id = %s
                ON CONFLICT (user_id) DO UPDATE SET
                    avg_rating = EXCLUDED.avg_rating,
                    total_reviews = EXCLUDED.total_reviews,
                    positive_count = EXCLUDED.positive_count,
                    negative_count = EXCLUDED.negative_count,
                    as_seller_avg = EXCLUDED.as_seller_avg,
                    as_buyer_avg = EXCLUDED.as_buyer_avg,
                    as_loader_avg = EXCLUDED.as_loader_avg,
                    updated_at = NOW()
                """,
                (target_id, target_id),
            )

    def get_public_user(self, conn: Connection, user_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT user_id, name, city, organization
                FROM users
                WHERE user_id = %s
                """,
                (user_id,),
            )
            return cur.fetchone()

    def get_rating_cache(self, conn: Connection, user_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT avg_rating, total_reviews, positive_count, negative_count,
                       as_seller_avg, as_buyer_avg, as_loader_avg
                FROM user_rating_cache
                WHERE user_id = %s
                """,
                (user_id,),
            )
            return cur.fetchone()

    def list_reviews(
        self,
        conn: Connection,
        target_id: int,
        *,
        role_filter: str = "all",
        limit: int = 10,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        where = "r.target_id = %s"
        params: list[Any] = [target_id]
        if role_filter != "all":
            where += " AND r.target_role = %s"
            params.append(role_filter)

        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) AS cnt FROM user_reviews r WHERE {where}", tuple(params))
            total = int(cur.fetchone()["cnt"])
            cur.execute(
                f"""
                SELECT r.id, r.author_id, u.name AS author_name, r.target_id, r.rating,
                       r.review_text, r.interaction_type, r.interaction_ref, r.target_role,
                       r.is_verified, r.created_at
                FROM user_reviews r
                LEFT JOIN users u ON u.user_id = r.author_id
                WHERE {where}
                ORDER BY r.created_at DESC, r.id DESC
                LIMIT %s OFFSET %s
                """,
                (*params, limit, offset),
            )
            return list(cur.fetchall()), total
