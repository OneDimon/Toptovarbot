from typing import Any

from psycopg import Connection


class CatalogRepository:
    def search_categories(
        self, conn: Connection, query: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        cleaned = query.strip()
        with conn.cursor() as cur:
            if not cleaned:
                cur.execute(
                    """
                    SELECT id, category_one, category_two, category_three
                    FROM categories_product
                    ORDER BY id ASC
                    LIMIT %s
                    """,
                    (limit,),
                )
                return list(cur.fetchall())

            pattern = f"%{cleaned}%"
            cur.execute(
                """
                SELECT id, category_one, category_two, category_three
                FROM categories_product
                WHERE category_one ILIKE %s
                   OR category_two ILIKE %s
                   OR category_three ILIKE %s
                ORDER BY
                    CASE
                        WHEN LOWER(TRIM(category_three)) = LOWER(%s) THEN 0
                        WHEN LOWER(TRIM(category_two)) = LOWER(%s) THEN 1
                        WHEN LOWER(TRIM(category_one)) = LOWER(%s) THEN 2
                        ELSE 3
                    END,
                    id ASC
                LIMIT %s
                """,
                (pattern, pattern, pattern, cleaned, cleaned, cleaned, limit),
            )
            return list(cur.fetchall())

    def find_seller_ids_by_category(
        self,
        conn: Connection,
        category_one: str,
        category_two: str,
        category_three: str,
    ) -> list[int]:
        c1 = category_one.strip()
        c2 = category_two.strip()
        c3 = category_three.strip()

        with conn.cursor() as cur:
            if c3:
                cur.execute(
                    """
                    SELECT DISTINCT user_id
                    FROM product
                    WHERE LOWER(TRIM(category_three)) = LOWER(%s)
                    ORDER BY user_id ASC
                    """,
                    (c3,),
                )
                rows = cur.fetchall()
                if rows:
                    return [int(r["user_id"]) for r in rows]

            if c2:
                cur.execute(
                    """
                    SELECT DISTINCT user_id
                    FROM product
                    WHERE LOWER(TRIM(category_two)) = LOWER(%s)
                    ORDER BY user_id ASC
                    """,
                    (c2,),
                )
                rows = cur.fetchall()
                if rows:
                    return [int(r["user_id"]) for r in rows]

            if c1:
                cur.execute(
                    """
                    SELECT DISTINCT user_id
                    FROM product
                    WHERE LOWER(TRIM(category)) = LOWER(%s)
                    ORDER BY user_id ASC
                    """,
                    (c1,),
                )
                rows = cur.fetchall()
                if rows:
                    return [int(r["user_id"]) for r in rows]

        return []

    def get_sellers_with_contacts(
        self, conn: Connection, user_ids: list[int]
    ) -> list[dict[str, Any]]:
        if not user_ids:
            return []
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.user_id, u.name,
                       COALESCE(c.contacts, to_jsonb(u) ->> 'contact') AS contact,
                       COALESCE(l.display_location, to_jsonb(u) ->> 'location') AS location
                FROM users AS u
                LEFT JOIN LATERAL (
                    SELECT TRIM(contacts) AS contacts
                    FROM contacts
                    WHERE user_id = u.user_id AND NULLIF(TRIM(contacts), '') IS NOT NULL
                    ORDER BY id
                    LIMIT 1
                ) AS c ON true
                LEFT JOIN LATERAL (
                    SELECT NULLIF(CONCAT_WS(', ', NULLIF(TRIM(name_of_place), ''),
                                            NULLIF(TRIM(address), '')), '') AS display_location
                    FROM location
                    WHERE user_id = u.user_id
                    ORDER BY id DESC
                    LIMIT 1
                ) AS l ON true
                WHERE u.user_id = ANY(%s)
                ORDER BY u.user_id ASC
                """,
                (user_ids,),
            )
            return list(cur.fetchall())

    def save_search_history(
        self,
        conn: Connection,
        buyer_id: int,
        category_three: str,
        result_ids: str,
        link: str,
    ) -> None:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO categories_search (category, datetime, user_id, result, link)
                VALUES (%s, CURRENT_DATE, %s, %s, %s)
                """,
                (category_three.strip(), buyer_id, result_ids, link),
            )

    def get_search_by_link(
        self, conn: Connection, link: str, buyer_id: int | None = None
    ) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT category, result, link
                FROM categories_search
                WHERE link = %s AND (%s::bigint IS NULL OR user_id = %s)
                ORDER BY id DESC
                LIMIT 1
                """,
                (link.strip(), buyer_id, buyer_id),
            )
            return cur.fetchone()
