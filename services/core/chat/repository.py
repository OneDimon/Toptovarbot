import json
from typing import Any

from psycopg import Connection

COMMUNITY_TITLE = "Чат сообщества"
COMMUNITY_SUBTITLE = "Обсуждения и вопросы участников"


def _format_location_subtitle(row: dict[str, Any] | None) -> str:
    if not row:
        return ""
    market = str(row.get("name_of_place") or "").strip()
    parts = [
        str(row.get(field)).strip()
        for field in ("sector", "building", "floar", "line", "place", "address")
        if row.get(field) is not None and str(row.get(field)).strip()
    ]
    details = ", ".join(parts)
    if market and details:
        return f"{market} · {details}"
    return market or details


class ChatRepository:
    def ensure_community_room(self, conn: Connection) -> dict[str, Any]:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO chat_rooms (room_type, title, subtitle)
                VALUES ('community', %s, %s)
                ON CONFLICT (room_type) WHERE room_type = 'community' DO NOTHING
                """,
                (COMMUNITY_TITLE, COMMUNITY_SUBTITLE),
            )
            cur.execute(
                """
                SELECT
                    r.id,
                    r.room_type,
                    r.buyer_id,
                    r.seller_id,
                    r.title,
                    r.subtitle,
                    r.last_message_at,
                    r.created_at,
                    r.updated_at,
                    lm.body AS last_message_body
                FROM chat_rooms r
                LEFT JOIN LATERAL (
                    SELECT body
                    FROM chat_messages m
                    WHERE m.room_id = r.id
                    ORDER BY m.id DESC
                    LIMIT 1
                ) lm ON TRUE
                WHERE r.room_type = 'community'
                LIMIT 1
                """
            )
            row = cur.fetchone()
            assert row is not None
            return dict(row)

    def user_exists(self, conn: Connection, user_id: int) -> bool:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM users WHERE user_id = %s LIMIT 1", (user_id,))
            return cur.fetchone() is not None

    def get_user_display_name(self, conn: Connection, user_id: int) -> str:
        with conn.cursor() as cur:
            cur.execute("SELECT name, organization FROM users WHERE user_id = %s LIMIT 1", (user_id,))
            row = cur.fetchone()
            if not row:
                return f"Пользователь #{user_id}"
            name = str(row.get("name") or "").strip()
            org = str(row.get("organization") or "").strip()
            return name or org or f"Пользователь #{user_id}"

    def get_seller_point_title_and_address(
        self, conn: Connection, seller_id: int
    ) -> tuple[str, str]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    u.organization,
                    u.name,
                    loc.name_of_place,
                    loc.sector,
                    loc.building,
                    loc.floar,
                    loc.line,
                    loc.place,
                    loc.address
                FROM users u
                LEFT JOIN LATERAL (
                    SELECT name_of_place, sector, building, floar, line, place, address
                    FROM location l
                    WHERE l.user_id = u.user_id
                    ORDER BY l.id DESC
                    LIMIT 1
                ) loc ON TRUE
                WHERE u.user_id = %s
                LIMIT 1
                """,
                (seller_id,),
            )
            row = cur.fetchone()
            if not row:
                return f"Точка #{seller_id}", ""
            org = str(row.get("organization") or "").strip()
            name = str(row.get("name") or "").strip()
            title = org or name or f"Точка #{seller_id}"
            subtitle = _format_location_subtitle(row)
            return title, subtitle

    def get_or_create_direct_room(
        self,
        conn: Connection,
        *,
        buyer_id: int,
        seller_id: int,
        title: str,
        subtitle: str,
    ) -> dict[str, Any]:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO chat_rooms (room_type, buyer_id, seller_id, title, subtitle)
                VALUES ('direct', %s, %s, %s, %s)
                ON CONFLICT (buyer_id, seller_id) WHERE room_type = 'direct'
                DO UPDATE SET
                    title = EXCLUDED.title,
                    subtitle = EXCLUDED.subtitle
                RETURNING id, room_type, buyer_id, seller_id, title, subtitle,
                          last_message_at, created_at, updated_at
                """,
                (buyer_id, seller_id, title, subtitle),
            )
            row = cur.fetchone()
            assert row is not None
            result = dict(row)
            cur.execute(
                "SELECT body FROM chat_messages WHERE room_id = %s ORDER BY id DESC LIMIT 1",
                (result["id"],),
            )
            lm = cur.fetchone()
            result["last_message_body"] = str(lm["body"]) if lm else None
            return result

    def list_user_direct_rooms(
        self, conn: Connection, user_id: int, limit: int = 50
    ) -> list[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    r.id,
                    r.room_type,
                    r.buyer_id,
                    r.seller_id,
                    r.title,
                    r.subtitle,
                    r.last_message_at,
                    r.created_at,
                    r.updated_at,
                    u_seller.organization AS seller_org,
                    u_seller.name AS seller_name,
                    u_buyer.name AS buyer_name,
                    loc.name_of_place,
                    loc.sector,
                    loc.building,
                    loc.floar,
                    loc.line,
                    loc.place,
                    loc.address,
                    lm.body AS last_message_body
                FROM chat_rooms r
                LEFT JOIN users u_seller ON u_seller.user_id = r.seller_id
                LEFT JOIN users u_buyer ON u_buyer.user_id = r.buyer_id
                LEFT JOIN LATERAL (
                    SELECT name_of_place, sector, building, floar, line, place, address
                    FROM location l
                    WHERE l.user_id = r.seller_id
                    ORDER BY l.id DESC
                    LIMIT 1
                ) loc ON TRUE
                LEFT JOIN LATERAL (
                    SELECT body
                    FROM chat_messages m
                    WHERE m.room_id = r.id
                    ORDER BY m.id DESC
                    LIMIT 1
                ) lm ON TRUE
                WHERE r.room_type = 'direct'
                  AND (r.buyer_id = %s OR r.seller_id = %s)
                ORDER BY COALESCE(r.last_message_at, r.updated_at) DESC, r.id DESC
                LIMIT %s
                """,
                (user_id, user_id, limit),
            )
            return [dict(row) for row in cur.fetchall()]

    def get_room(self, conn: Connection, room_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    r.id,
                    r.room_type,
                    r.buyer_id,
                    r.seller_id,
                    r.title,
                    r.subtitle,
                    r.last_message_at,
                    r.created_at,
                    r.updated_at,
                    u_seller.organization AS seller_org,
                    u_seller.name AS seller_name,
                    u_buyer.name AS buyer_name,
                    loc.name_of_place,
                    loc.sector,
                    loc.building,
                    loc.floar,
                    loc.line,
                    loc.place,
                    loc.address,
                    lm.body AS last_message_body
                FROM chat_rooms r
                LEFT JOIN users u_seller ON u_seller.user_id = r.seller_id
                LEFT JOIN users u_buyer ON u_buyer.user_id = r.buyer_id
                LEFT JOIN LATERAL (
                    SELECT name_of_place, sector, building, floar, line, place, address
                    FROM location l
                    WHERE l.user_id = r.seller_id
                    ORDER BY l.id DESC
                    LIMIT 1
                ) loc ON TRUE
                LEFT JOIN LATERAL (
                    SELECT body
                    FROM chat_messages m
                    WHERE m.room_id = r.id
                    ORDER BY m.id DESC
                    LIMIT 1
                ) lm ON TRUE
                WHERE r.id = %s
                LIMIT 1
                """,
                (room_id,),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def list_messages(
        self,
        conn: Connection,
        room_id: int,
        *,
        before_id: int | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        conditions = ["m.room_id = %s"]
        params: list[Any] = [room_id]
        if before_id is not None:
            conditions.append("m.id < %s")
            params.append(before_id)
        where_sql = " AND ".join(conditions)
        params.append(limit)
        with conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT
                    m.id,
                    m.room_id,
                    m.sender_id,
                    COALESCE(NULLIF(BTRIM(u.name), ''), NULLIF(BTRIM(u.organization), ''), 'Участник #' || m.sender_id::text) AS sender_name,
                    m.body,
                    m.created_at
                FROM chat_messages m
                LEFT JOIN users u ON u.user_id = m.sender_id
                WHERE {where_sql}
                ORDER BY m.id DESC
                LIMIT %s
                """,
                tuple(params),
            )
            rows = [dict(row) for row in cur.fetchall()]
        rows.reverse()
        return rows

    def get_message_by_idempotency(
        self,
        conn: Connection,
        *,
        room_id: int,
        sender_id: int,
        idempotency_key: str,
    ) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    m.id,
                    m.room_id,
                    m.sender_id,
                    COALESCE(NULLIF(BTRIM(u.name), ''), NULLIF(BTRIM(u.organization), ''), 'Участник #' || m.sender_id::text) AS sender_name,
                    m.body,
                    m.created_at
                FROM chat_messages m
                LEFT JOIN users u ON u.user_id = m.sender_id
                WHERE m.room_id = %s
                  AND m.sender_id = %s
                  AND m.idempotency_key = %s
                LIMIT 1
                """,
                (room_id, sender_id, idempotency_key),
            )
            row = cur.fetchone()
            return dict(row) if row else None

    def insert_message(
        self,
        conn: Connection,
        *,
        room_id: int,
        sender_id: int,
        body: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO chat_messages (room_id, sender_id, body, idempotency_key)
                VALUES (%s, %s, %s, %s)
                RETURNING id, room_id, sender_id, body, created_at
                """,
                (room_id, sender_id, body, idempotency_key),
            )
            inserted = cur.fetchone()
            assert inserted is not None
            cur.execute(
                """
                UPDATE chat_rooms
                SET last_message_at = %s,
                    updated_at = NOW()
                WHERE id = %s
                """,
                (inserted["created_at"], room_id),
            )
            row = dict(inserted)
            row["sender_name"] = self.get_user_display_name(conn, sender_id)
            return row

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
                    json.dumps(payload, ensure_ascii=False, default=str),
                ),
            )
            row = cur.fetchone()
            assert row is not None
            return int(row["id"])
