import hashlib
import json
from typing import Callable

from psycopg import Connection

from core.delivery.repository import DeliveryRepository
from core.delivery.schemas import (
    CreateDeliveryRequest,
    DeliveryOrderDTO,
    TakeDeliveryRequest,
    TakeDeliveryResponse,
)
from core.errors import CoreError
from core.users.roles import require_ready_role


def _require_active_subscription(conn: Connection, user_id: int) -> None:
    row = conn.execute(
        """
        SELECT subscription, date_end_subscription
        FROM users
        WHERE user_id = %s
        """,
        (user_id,),
    ).fetchone()
    if not row or not row["subscription"]:
        raise CoreError(
            code="subscription_required",
            message="Требуется активная подписка грузчика",
            status_code=403,
        )
    end_dt = row["date_end_subscription"]
    if end_dt is not None:
        is_active = conn.execute(
            "SELECT (%s::timestamptz > NOW()) AS ok",
            (end_dt,),
        ).fetchone()
        if not is_active or not is_active["ok"]:
            raise CoreError(
                code="subscription_required",
                message="Срок подписки грузчика истёк",
                status_code=403,
            )


def _hash_request(payload: TakeDeliveryRequest) -> str:
    canonical = json.dumps(
        {"order_id": payload.order_id, "loader_id": payload.loader_id},
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def take_delivery(
    conn: Connection,
    payload: TakeDeliveryRequest,
    idempotency_key: str,
    repo: DeliveryRepository | None = None,
    before_outbox_hook: Callable[[], None] | None = None,
) -> TakeDeliveryResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError(
            code="missing_idempotency_key",
            message="Idempotency-Key header is required",
            status_code=400,
        )

    repository = repo or DeliveryRepository()
    request_hash = _hash_request(payload)
    scoped_key = hashlib.sha256(
        f"delivery.take:{payload.loader_id}:{idempotency_key}".encode("utf-8")
    ).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        require_ready_role(conn, payload.loader_id, "loader")
        _require_active_subscription(conn, payload.loader_id)

        existing = repository.get_idempotency(conn, scoped_key)
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise CoreError(
                    code="idempotency_conflict",
                    message="Idempotency-Key already used with different payload",
                    status_code=409,
                )
            cached = dict(existing["response_body"])
            cached["idempotent_replay"] = True
            return TakeDeliveryResponse.model_validate(cached)

        order_row = repository.take_order(
            conn, order_id=payload.order_id, loader_id=payload.loader_id
        )
        if order_row is None:
            raise CoreError(
                code="delivery_not_available",
                message="Delivery order is not available to take",
                status_code=409,
                details={"order_id": payload.order_id},
            )

        if before_outbox_hook is not None:
            before_outbox_hook()

        outbox_id = repository.insert_outbox(
            conn,
            event_type="delivery.taken",
            aggregate_type="delivery_order",
            aggregate_id=str(order_row["id"]),
            payload={
                "order_id": order_row["id"],
                "buyer_id": order_row["buyer_id"],
                "loader_id": order_row["loader_id"],
            },
        )

        order_dto = DeliveryOrderDTO.model_validate(order_row)
        response = TakeDeliveryResponse(
            order=order_dto,
            outbox_event_id=outbox_id,
            idempotent_replay=False,
        )
        repository.save_idempotency(
            conn,
            idempotency_key=scoped_key,
            operation="take_delivery",
            request_hash=request_hash,
            status_code=200,
            response_body=response.model_dump(mode="json"),
        )
        return response



def create_delivery(
    conn: Connection, buyer_id: int, payload: CreateDeliveryRequest, key: str
) -> DeliveryOrderDTO:
    if not key.strip() or len(key) > 128:
        raise CoreError("invalid_idempotency_key", "Нужен ключ подтверждения заявки", 400)

    scoped_key = hashlib.sha256(f"delivery.create:{buyer_id}:{key}".encode()).hexdigest()
    request_hash = hashlib.sha256(payload.model_dump_json().encode()).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)
    repository = DeliveryRepository()

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        existing = repository.get_idempotency(conn, scoped_key)
        if existing:
            if existing["request_hash"] != request_hash:
                raise CoreError("idempotency_conflict", "Подтверждение уже использовано", 409)
            return DeliveryOrderDTO.model_validate(existing["response_body"])

        row = conn.execute(
            """
            INSERT INTO delivery_order (buyer_id, description, address_from, address_to)
            VALUES (%s, %s, %s, %s) RETURNING *
            """,
            (buyer_id, payload.description, payload.address_from, payload.address_to),
        ).fetchone()
        order = DeliveryOrderDTO.model_validate(row)
        repository.save_idempotency(
            conn, scoped_key, "create_delivery", request_hash, 201, order.model_dump(mode="json")
        )
        return order


def list_buyer_deliveries(conn: Connection, buyer_id: int) -> list[DeliveryOrderDTO]:
    rows = conn.execute(
        "SELECT * FROM delivery_order WHERE buyer_id = %s ORDER BY id DESC",
        (buyer_id,),
    ).fetchall()
    return [DeliveryOrderDTO.model_validate(row) for row in rows]



def get_buyer_delivery(conn: Connection, buyer_id: int, order_id: int) -> DeliveryOrderDTO:
    row = conn.execute(
        "SELECT * FROM delivery_order WHERE id = %s AND buyer_id = %s",
        (order_id, buyer_id),
    ).fetchone()
    if row is None:
        raise CoreError("delivery_not_found", "Заявка не найдена", 404)
    return DeliveryOrderDTO.model_validate(row)
