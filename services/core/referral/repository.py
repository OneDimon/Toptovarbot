from typing import Any

from psycopg import Connection

REFERRAL_SORT_ALLOWLIST: dict[str, str] = {
    "points_desc": "COALESCE(r.points, 0) DESC, r.user_id ASC",
    "nso_desc": "COALESCE(r.nso, 0) DESC, r.user_id ASC",
    "balance_desc": "COALESCE(r.balance, 0) DESC, r.user_id ASC",
    "status_desc": "COALESCE(rk.sort_order, 0) DESC, COALESCE(r.points, 0) DESC, r.user_id ASC",
    "name_asc": "LOWER(COALESCE(u.name, '')) ASC, r.user_id ASC",
}


def _resolve_sort_clause(sort: str) -> str:
    key = (sort or "").strip().lower()
    return REFERRAL_SORT_ALLOWLIST.get(key, REFERRAL_SORT_ALLOWLIST["points_desc"])


def _build_referral_filters(
    *,
    q: str = "",
    status: str = "",
    active: str = "",
) -> tuple[list[str], list[Any]]:
    conditions: list[str] = []
    params: list[Any] = []

    q_clean = (q or "").strip()
    if q_clean:
        pattern = f"%{q_clean}%"
        conditions.append("(COALESCE(u.name, '') ILIKE %s OR r.user_id::text ILIKE %s)")
        params.extend([pattern, pattern])

    status_clean = (status or "").strip()
    if status_clean and status_clean.lower() != "all":
        conditions.append("COALESCE(r.status, 'ASSISTANT') = %s")
        params.append(status_clean)

    active_clean = (active or "").strip().lower()
    if active_clean == "active":
        conditions.append("COALESCE(r.points, 0) > 0")
    elif active_clean == "inactive":
        conditions.append("COALESCE(r.points, 0) <= 0")

    return conditions, params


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

    def count_direct_referrals(
        self,
        conn: Connection,
        referrer_id: int,
        *,
        q: str = "",
        status: str = "",
        active: str = "",
    ) -> tuple[int, int]:
        filter_sql, filter_params = _build_referral_filters(q=q, status=status, active=active)
        where_sql = " AND ".join(["r.referrer_id = %s", "r.user_id <> %s", *filter_sql])
        sql = f"""
            SELECT
                COUNT(*)::int AS total_direct,
                COUNT(*) FILTER (
                    WHERE COALESCE(r.points, 0) > 0 OR COALESCE(r.group_points, 0) > 0
                )::int AS active_direct
            FROM referral r
            LEFT JOIN users u ON u.user_id = r.user_id
            WHERE {where_sql}
        """
        with conn.cursor() as cur:
            cur.execute(sql, (referrer_id, referrer_id, *filter_params))
            row = cur.fetchone()
            if not row:
                return 0, 0
            return int(row["total_direct"] or 0), int(row["active_direct"] or 0)

    def list_direct_referrals(
        self,
        conn: Connection,
        referrer_id: int,
        limit: int = 100,
        offset: int = 0,
        *,
        q: str = "",
        status: str = "",
        active: str = "",
        sort: str = "points_desc",
    ) -> list[dict[str, Any]]:
        filter_sql, filter_params = _build_referral_filters(q=q, status=status, active=active)
        where_sql = " AND ".join(["r.referrer_id = %s", "r.user_id <> %s", *filter_sql])
        order_sql = _resolve_sort_clause(sort)
        sql = f"""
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
            LEFT JOIN rank_config rk ON rk.rank_name = COALESCE(r.status, 'ASSISTANT')
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
        """
        with conn.cursor() as cur:
            cur.execute(sql, (referrer_id, referrer_id, *filter_params, limit, offset))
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

    def count_children_for_users(
        self, conn: Connection, user_ids: list[int]
    ) -> dict[int, int]:
        if not user_ids:
            return {}
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    referrer_id,
                    COUNT(*)::int AS cnt
                FROM referral
                WHERE referrer_id = ANY(%s)
                  AND user_id <> referrer_id
                GROUP BY referrer_id
                """,
                (user_ids,),
            )
            return {int(row["referrer_id"]): int(row["cnt"] or 0) for row in cur.fetchall()}

    def is_in_subtree(
        self,
        conn: Connection,
        root_id: int,
        target_id: int,
        max_depth: int = 32,
    ) -> bool:
        if root_id == target_id:
            return True
        with conn.cursor() as cur:
            cur.execute(
                """
                WITH RECURSIVE ancestors AS (
                    SELECT
                        r.user_id,
                        r.referrer_id,
                        0 AS depth,
                        ARRAY[r.user_id] AS path
                    FROM referral r
                    WHERE r.user_id = %s

                    UNION ALL

                    SELECT
                        parent.user_id,
                        parent.referrer_id,
                        a.depth + 1 AS depth,
                        a.path || parent.user_id AS path
                    FROM referral parent
                    INNER JOIN ancestors a ON parent.user_id = a.referrer_id
                    WHERE a.referrer_id IS NOT NULL
                      AND a.referrer_id <> a.user_id
                      AND a.depth < %s
                      AND NOT (parent.user_id = ANY(a.path))
                )
                SELECT 1 AS found
                FROM ancestors
                WHERE user_id = %s OR (referrer_id = %s AND depth < %s)
                LIMIT 1
                """,
                (target_id, max_depth, root_id, root_id, max_depth),
            )
            return cur.fetchone() is not None

    def list_children_page(
        self,
        conn: Connection,
        parent_id: int,
        *,
        q: str = "",
        status: str = "",
        active: str = "",
        sort: str = "points_desc",
        limit: int = 10,
        offset: int = 0,
    ) -> tuple[int, list[dict[str, Any]]]:
        filter_sql, filter_params = _build_referral_filters(q=q, status=status, active=active)
        where_sql = " AND ".join(["r.referrer_id = %s", "r.user_id <> %s", *filter_sql])
        order_sql = _resolve_sort_clause(sort)
        count_sql = f"""
            SELECT COUNT(*)::int AS total
            FROM referral r
            LEFT JOIN users u ON u.user_id = r.user_id
            WHERE {where_sql}
        """
        data_sql = f"""
            SELECT
                r.id,
                r.user_id,
                r.referrer_id,
                COALESCE(NULLIF(BTRIM(u.name), ''), 'Пользователь ' || r.user_id::text) AS name,
                COALESCE(r.status, 'ASSISTANT') AS status,
                r.last_status,
                r.potential_status,
                COALESCE(r.points, 0) AS points,
                COALESCE(r.group_points, 0) AS group_points,
                COALESCE(r.sop, 0) AS sop,
                COALESCE(cc.children_count, 0)::int AS children_count
            FROM referral r
            LEFT JOIN users u ON u.user_id = r.user_id
            LEFT JOIN rank_config rk ON rk.rank_name = COALESCE(r.status, 'ASSISTANT')
            LEFT JOIN LATERAL (
                SELECT COUNT(*)::int AS children_count
                FROM referral c
                WHERE c.referrer_id = r.user_id
                  AND c.user_id <> r.user_id
            ) cc ON TRUE
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
        """
        with conn.cursor() as cur:
            cur.execute(count_sql, (parent_id, parent_id, *filter_params))
            count_row = cur.fetchone()
            total = int(count_row["total"] or 0) if count_row else 0
            if total == 0:
                return 0, []
            cur.execute(data_sql, (parent_id, parent_id, *filter_params, limit, offset))
            return total, list(cur.fetchall())

    def count_all_referrals(self, conn: Connection) -> int:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*)::int AS total FROM referral")
            row = cur.fetchone()
            return int(row["total"] or 0) if row else 0

    def list_admin_tree_entries(
        self,
        conn: Connection,
        *,
        q: str = "",
        status: str = "",
        active: str = "",
        sort: str = "points_desc",
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[str, int, list[dict[str, Any]]]:
        filter_sql, filter_params = _build_referral_filters(q=q, status=status, active=active)
        sort_clause = _resolve_sort_clause(sort)
        if filter_sql:
            mode = "search"
            where_sql = " AND ".join(filter_sql)
            order_sql = sort_clause
        else:
            mode = "roots"
            where_sql = "(r.referrer_id IS NULL OR r.referrer_id = r.user_id)"
            order_sql = f"COALESCE(cc.children_count, 0) DESC, {sort_clause}"

        count_sql = f"""
            SELECT COUNT(*)::int AS total
            FROM referral r
            LEFT JOIN users u ON u.user_id = r.user_id
            WHERE {where_sql}
        """
        data_sql = f"""
            SELECT
                r.id,
                r.user_id,
                r.referrer_id,
                COALESCE(NULLIF(BTRIM(u.name), ''), 'Пользователь ' || r.user_id::text) AS name,
                COALESCE(r.status, 'ASSISTANT') AS status,
                r.last_status,
                r.potential_status,
                COALESCE(r.points, 0) AS points,
                COALESCE(r.group_points, 0) AS group_points,
                COALESCE(r.sop, 0) AS sop,
                COALESCE(cc.children_count, 0)::int AS children_count
            FROM referral r
            LEFT JOIN users u ON u.user_id = r.user_id
            LEFT JOIN rank_config rk ON rk.rank_name = COALESCE(r.status, 'ASSISTANT')
            LEFT JOIN LATERAL (
                SELECT COUNT(*)::int AS children_count
                FROM referral c
                WHERE c.referrer_id = r.user_id
                  AND c.user_id <> r.user_id
            ) cc ON TRUE
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT %s OFFSET %s
        """
        with conn.cursor() as cur:
            cur.execute(count_sql, tuple(filter_params))
            count_row = cur.fetchone()
            total = int(count_row["total"] or 0) if count_row else 0
            if total == 0:
                return mode, 0, []
            cur.execute(data_sql, (*filter_params, limit, offset))
            return mode, total, list(cur.fetchall())
