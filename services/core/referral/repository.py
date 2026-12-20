from typing import Any

from psycopg import Connection


class ReferralRepository:
    def get_user_referral(self, conn: Connection, user_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    r.user_id,
                    r.link,
                    r.referrer_id,
                    r.points,
                    r.group_points,
                    r.sop,
                    COALESCE(r.nso, 0) AS nso,
                    COALESCE(r.lgo, 0) AS lgo,
                    COALESCE(r.sgo, 0) AS sgo,
                    COALESCE(r.locked_min_rank, 'ASSISTANT') AS locked_min_rank,
                    COALESCE(r.rank_history, '[]'::jsonb) AS rank_history,
                    COALESCE(r.was_director_prev_month, FALSE) AS was_director_prev_month,
                    COALESCE(r.ever_director, FALSE) AS ever_director,
                    r.status,
                    r.last_status,
                    r.balance,
                    r.potential_status,
                    u.name
                FROM referral r
                LEFT JOIN users u ON u.user_id = r.user_id
                WHERE r.user_id = %s
                LIMIT 1
                """,
                (user_id,),
            )
            return cur.fetchone()

    def get_user_name(self, conn: Connection, user_id: int) -> str | None:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name FROM users WHERE user_id = %s LIMIT 1",
                (user_id,),
            )
            row = cur.fetchone()
            return str(row["name"]) if row and row.get("name") else None

    def get_user_rights(self, conn: Connection, user_id: int) -> str | None:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT rights FROM users WHERE user_id = %s LIMIT 1",
                (user_id,),
            )
            row = cur.fetchone()
            return str(row["rights"]) if row and row.get("rights") else None

    def count_direct_referrals(self, conn: Connection, referrer_id: int) -> tuple[int, int]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*)::int AS total_direct,
                    COUNT(*) FILTER (
                        WHERE COALESCE(points, 0) > 0 OR COALESCE(group_points, 0) > 0
                    )::int AS active_direct
                FROM referral
                WHERE referrer_id = %s
                  AND user_id <> %s
                """,
                (referrer_id, referrer_id),
            )
            row = cur.fetchone()
            if not row:
                return 0, 0
            return int(row["total_direct"] or 0), int(row["active_direct"] or 0)

    def list_direct_referrals(
        self, conn: Connection, referrer_id: int, limit: int = 100
    ) -> list[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    r.user_id,
                    COALESCE(NULLIF(BTRIM(u.name), ''), 'Пользователь ' || r.user_id::text) AS name,
                    COALESCE(r.status, 'ASSISTANT') AS status,
                    COALESCE(r.points, 0) AS points,
                    COALESCE(r.group_points, 0) AS group_points,
                    COALESCE(r.sop, 0) AS sop,
                    COALESCE(rc.avg_rating, 0) AS rating_avg,
                    COALESCE(rc.total_reviews, 0) AS rating_count
                FROM referral r
                LEFT JOIN users u ON u.user_id = r.user_id
                LEFT JOIN user_rating_cache rc ON rc.user_id = r.user_id
                WHERE r.referrer_id = %s
                  AND r.user_id <> %s
                ORDER BY COALESCE(r.points, 0) DESC, r.id ASC
                LIMIT %s
                """,
                (referrer_id, referrer_id, limit),
            )
            return list(cur.fetchall())

    def get_rank_config(self, conn: Connection, rank_name: str) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT rank_name, min_nso, min_lo_month, min_lgo_month,
                       subscription_cost, sort_order,
                       min_director_branches, min_master_branches,
                       min_directors_in_gens, directors_gen_depth,
                       alt_directors_in_gens, alt_min_sop,
                       is_director_rank, is_master_rank
                FROM rank_config
                WHERE rank_name = %s
                LIMIT 1
                """,
                (rank_name,),
            )
            return cur.fetchone()

    def get_next_rank(self, conn: Connection, current_status: str) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT sort_order
                FROM rank_config
                WHERE rank_name = %s
                LIMIT 1
                """,
                (current_status,),
            )
            current = cur.fetchone()
            if current is None:
                return None
            cur.execute(
                """
                SELECT rank_name, min_nso, min_lo_month, min_lgo_month,
                       subscription_cost, min_director_branches, min_master_branches
                FROM rank_config
                WHERE sort_order > %s
                ORDER BY sort_order ASC
                LIMIT 1
                """,
                (current["sort_order"],),
            )
            return cur.fetchone()

    def get_subtree_rows(
        self,
        conn: Connection,
        root_user_id: int,
        max_level: int = 8,
        max_nodes: int = 200,
    ) -> list[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                WITH RECURSIVE referral_tree AS (
                    SELECT
                        r.id,
                        r.user_id,
                        r.referrer_id,
                        r.points,
                        r.group_points,
                        r.sop,
                        r.status,
                        r.last_status,
                        r.potential_status,
                        1 AS level
                    FROM referral r
                    WHERE r.referrer_id = %s
                      AND r.user_id <> %s

                    UNION ALL

                    SELECT
                        r.id,
                        r.user_id,
                        r.referrer_id,
                        r.points,
                        r.group_points,
                        r.sop,
                        r.status,
                        r.last_status,
                        r.potential_status,
                        rt.level + 1
                    FROM referral r
                    INNER JOIN referral_tree rt ON r.referrer_id = rt.user_id
                    WHERE rt.level < %s
                      AND r.user_id <> rt.user_id
                )
                SELECT
                    rt.id,
                    rt.user_id,
                    rt.referrer_id,
                    COALESCE(NULLIF(BTRIM(u.name), ''), 'Пользователь ' || rt.user_id::text) AS name,
                    rt.level,
                    COALESCE(rt.status, 'ASSISTANT') AS status,
                    rt.last_status,
                    rt.potential_status,
                    COALESCE(rt.points, 0) AS points,
                    COALESCE(rt.group_points, 0) AS group_points,
                    COALESCE(rt.sop, 0) AS sop
                FROM referral_tree rt
                LEFT JOIN users u ON u.user_id = rt.user_id
                ORDER BY rt.level ASC, rt.id ASC
                LIMIT %s
                """,
                (root_user_id, root_user_id, max_level, max_nodes),
            )
            return list(cur.fetchall())
