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
