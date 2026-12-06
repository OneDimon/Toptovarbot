import json
from typing import Any

from psycopg import Connection


class DeliveryRepository:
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

    def take_order(
        self, conn: Connection, order_id: int, loader_id: int
    ) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE delivery_order
                SET loader_id = %s,
                    status = 'taken',
                    taken_at = CURRENT_TIMESTAMP
                WHERE id = %s
                  AND status = 'new'
                  AND loader_id IS NULL
                RETURNING id, buyer_id, loader_id, seller_id, description,
                          address_from, address_to, status, created_at, taken_at
                """,
                (loader_id, order_id),
            )
            return cur.fetchone()

    def insert_outbox(
        self,
        conn: Connection,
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
                (event_type, aggregate_type, aggregate_id, json.dumps(payload, default=str)),
            )
            row = cur.fetchone()
            assert row is not None
            return int(row["id"])

    def list_open_orders(self, conn: Connection) -> list[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, buyer_id, loader_id, seller_id, description,
                       address_from, address_to, status, photo_done, comment_done,
                       created_at, taken_at, in_progress_at, done_at
                FROM delivery_order
                WHERE status = 'new' AND loader_id IS NULL
                ORDER BY id DESC
                """
            )
            return list(cur.fetchall())

    def list_loader_orders(self, conn: Connection, loader_id: int) -> list[dict[str, Any]]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, buyer_id, loader_id, seller_id, description,
                       address_from, address_to, status, photo_done, comment_done,
                       created_at, taken_at, in_progress_at, done_at
                FROM delivery_order
                WHERE loader_id = %s
                ORDER BY id DESC
                """,
                (loader_id,),
            )
            return list(cur.fetchall())

    def get_loader_location_tokens(self, conn: Connection, loader_id: int) -> list[str]:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT l.id, l.name_of_place, l.address, l.floar
                FROM location_loader l
                WHERE l.user_id = %s
                ORDER BY l.id DESC
                LIMIT 1
                """,
                (loader_id,),
            )
            loc = cur.fetchone()
            if not loc:
                return []
            tokens: list[str] = []
            for key in ("name_of_place", "address", "floar"):
                val = str(loc.get(key) or "").strip().lower()
                if val:
                    tokens.append(val)
            cur.execute(
                "SELECT line FROM location_loader_lines WHERE location_loader_id = %s",
                (loc["id"],),
            )
            for row in cur.fetchall():
                line = str(row.get("line") or "").strip().lower()
                if line:
                    tokens.append(line)
            return tokens

    def get_order_by_id(self, conn: Connection, order_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, buyer_id, loader_id, seller_id, description,
                       address_from, address_to, status, photo_done, comment_done,
                       created_at, taken_at, in_progress_at, done_at
                FROM delivery_order
                WHERE id = %s
                """,
                (order_id,),
            )
            return cur.fetchone()

    def start_order(self, conn: Connection, order_id: int, loader_id: int) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE delivery_order
                SET status = 'in_progress',
                    in_progress_at = CURRENT_TIMESTAMP
                WHERE id = %s
                  AND loader_id = %s
                  AND status = 'taken'
                RETURNING id, buyer_id, loader_id, seller_id, description,
                          address_from, address_to, status, photo_done, comment_done,
                          created_at, taken_at, in_progress_at, done_at
                """,
                (order_id, loader_id),
            )
            return cur.fetchone()

    def complete_order(
        self,
        conn: Connection,
        order_id: int,
        loader_id: int,
        photo_done: str,
        comment_done: str | None,
    ) -> dict[str, Any] | None:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE delivery_order
                SET status = 'done',
                    photo_done = %s,
                    comment_done = %s,
                    done_at = CURRENT_TIMESTAMP
                WHERE id = %s
                  AND loader_id = %s
                  AND status = 'in_progress'
                RETURNING id, buyer_id, loader_id, seller_id, description,
                          address_from, address_to, status, photo_done, comment_done,
                          created_at, taken_at, in_progress_at, done_at
                """,
                (photo_done, comment_done, order_id, loader_id),
            )
            return cur.fetchone()
