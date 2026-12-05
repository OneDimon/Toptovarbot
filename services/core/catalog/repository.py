from typing import Any

from psycopg import Connection


class CatalogRepository:
    def search_categories(
        self, conn: Connection, query: str, limit: int = 50, *,
        category_one: str = "", category_two: str = "",
    ) -> list[dict[str, Any]]:
        cleaned = query.strip()
        pattern = f"%{cleaned}%"
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, category_one, category_two, category_three
                FROM categories_product
                WHERE (%(category_one)s = '' OR LOWER(TRIM(category_one)) = LOWER(%(category_one)s))
                  AND (%(category_two)s = '' OR LOWER(TRIM(category_two)) = LOWER(%(category_two)s))
                  AND (%(query)s = '' OR category_one ILIKE %(pattern)s OR category_two ILIKE %(pattern)s
                       OR category_three ILIKE %(pattern)s)
                ORDER BY CASE
                    WHEN %(query)s = '' THEN 0
                    WHEN LOWER(TRIM(category_three)) = LOWER(%(query)s) THEN 0
                    WHEN LOWER(TRIM(category_two)) = LOWER(%(query)s) THEN 1
                    WHEN LOWER(TRIM(category_one)) = LOWER(%(query)s) THEN 2
                    ELSE 3
                END, id
                LIMIT %(limit)s
                """,
                {"category_one": category_one.strip(), "category_two": category_two.strip(),
                 "pattern": pattern, "query": cleaned, "limit": limit},
            )
            return list(cur.fetchall())

    def find_seller_ids_by_category(
        self,
        conn: Connection,
        category_one: str,
        category_two: str,
        category_three: str,
    ) -> list[int]:
        return [row["user_id"] for row in self.find_seller_category_matches(
            conn, category_one, category_two, category_three,
        )]

    def find_seller_category_matches(
        self, conn: Connection, category_one: str, category_two: str, category_three: str,
    ) -> list[dict[str, Any]]:
        params = {
            "category_one": category_one.strip(),
            "category_two": category_two.strip(),
            "category_three": category_three.strip(),
        }
        with conn.cursor() as cur:
            cur.execute(
                """
                WITH matches AS (
                    SELECT user_id, COALESCE(TRIM(category), '') AS category_one,
                           COALESCE(TRIM(category_two), '') AS category_two,
                           COALESCE(TRIM(category_three), '') AS category_three,
                           CASE
                        WHEN %(category_three)s <> ''
                             AND LOWER(TRIM(category_three)) = LOWER(%(category_three)s)
                             AND (%(category_two)s = ''
                                  OR NULLIF(TRIM(category_two), '') IS NULL
                                  OR LOWER(TRIM(category_two)) = LOWER(%(category_two)s))
                            THEN 3
                        WHEN %(category_two)s <> ''
                             AND LOWER(TRIM(category_two)) = LOWER(%(category_two)s)
                            THEN 2
                        WHEN %(category_one)s <> ''
                             AND LOWER(TRIM(category)) = LOWER(%(category_one)s) THEN 1
                        ELSE 0
                    END AS match_level
                    FROM product
                    WHERE available IS NOT FALSE
                      AND (%(category_one)s = ''
                           OR NULLIF(TRIM(category), '') IS NULL
                           OR LOWER(TRIM(category)) = LOWER(%(category_one)s))
                ), scope AS (
                    SELECT CASE
                        WHEN %(category_three)s <> ''
                             AND COUNT(*) FILTER (WHERE match_level = 3) >= 10 THEN 3
                        WHEN %(category_two)s <> ''
                             AND COUNT(*) FILTER (WHERE match_level >= 2) >= 10 THEN 2
                        ELSE 1
                    END AS minimum_level
                    FROM matches
                ), seller_categories AS (
                    SELECT user_id, category_one, category_two, category_three, MAX(match_level) AS match_level
                    FROM matches CROSS JOIN scope
                    WHERE match_level >= minimum_level
                    GROUP BY user_id, category_one, category_two, category_three
                )
                SELECT user_id, jsonb_agg(
                    jsonb_build_object(
                        'category_one', category_one, 'category_two', category_two, 'category_three', category_three
                    )
                    ORDER BY match_level DESC, category_one, category_two, category_three
                ) AS matched_categories
                FROM seller_categories
                GROUP BY user_id
                ORDER BY MAX(match_level) DESC, user_id ASC
                """,
                params,
            )
            return list(cur.fetchall())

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
                ORDER BY array_position(%s::bigint[], u.user_id)
                """,
                (user_ids, user_ids),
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
