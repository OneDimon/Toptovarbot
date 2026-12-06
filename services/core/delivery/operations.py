import hashlib
import json
from typing import Callable

from psycopg import Connection

from core.delivery.repository import DeliveryRepository
from core.delivery.schemas import (
    CreateDeliveryRequest,
    DeliveryOrderDTO,
    DeliveryTransitionResponse,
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


def _matches_loader_tokens(row: dict, tokens: list[str]) -> bool:
    if not tokens:
        return False
    haystack = f"{row.get('address_from') or ''} {row.get('address_to') or ''}".lower()
    return any(tok in haystack for tok in tokens)


def list_open_deliveries_for_loader(
    conn: Connection,
    loader_id: int,
    *,
    only_matching: bool = False,
    repo: DeliveryRepository | None = None,
) -> list[DeliveryOrderDTO]:
    repository = repo or DeliveryRepository()
    require_ready_role(conn, loader_id, "loader")
    _require_active_subscription(conn, loader_id)

    tokens = repository.get_loader_location_tokens(conn, loader_id)
    rows = repository.list_open_orders(conn)
    items: list[DeliveryOrderDTO] = []
    for row in rows:
        matched = _matches_loader_tokens(row, tokens)
        if only_matching and not matched:
            continue
        dto = DeliveryOrderDTO.model_validate(row)
        dto.matches_location = matched
        items.append(dto)
    items.sort(key=lambda item: (not bool(item.matches_location), -item.id))
    return items


def list_loader_deliveries(
    conn: Connection,
    loader_id: int,
    *,
    repo: DeliveryRepository | None = None,
) -> list[DeliveryOrderDTO]:
    repository = repo or DeliveryRepository()
    require_ready_role(conn, loader_id, "loader")
    rows = repository.list_loader_orders(conn, loader_id)
    return [DeliveryOrderDTO.model_validate(row) for row in rows]


def _check_order_transition_error(
    conn: Connection,
    repository: DeliveryRepository,
    order_id: int,
    loader_id: int,
    expected_status: str,
) -> None:
    existing = repository.get_order_by_id(conn, order_id)
    if existing is None:
        raise CoreError("delivery_not_found", "Заявка не найдена", 404, details={"order_id": order_id})
    if existing["loader_id"] != loader_id:
        raise CoreError("forbidden", "Заявка назначена другому грузчику", 403)
    raise CoreError(
        "invalid_delivery_state",
        f"Операция недоступна для статуса '{existing['status']}' (ожидается '{expected_status}')",
        409,
        details={"status": existing["status"], "expected": expected_status},
    )


def start_delivery(
    conn: Connection,
    *,
    order_id: int,
    loader_id: int,
    idempotency_key: str,
    repo: DeliveryRepository | None = None,
) -> DeliveryTransitionResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)

    repository = repo or DeliveryRepository()
    scoped_key = hashlib.sha256(f"delivery.start:{loader_id}:{idempotency_key}".encode("utf-8")).hexdigest()
    request_hash = hashlib.sha256(
        json.dumps({"order_id": order_id, "loader_id": loader_id}, sort_keys=True).encode("utf-8")
    ).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        require_ready_role(conn, loader_id, "loader")

        existing = repository.get_idempotency(conn, scoped_key)
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise CoreError("idempotency_conflict", "Idempotency-Key already used with different payload", 409)
            cached = dict(existing["response_body"])
            cached["idempotent_replay"] = True
            return DeliveryTransitionResponse.model_validate(cached)

        order_row = repository.start_order(conn, order_id=order_id, loader_id=loader_id)
        if order_row is None:
            _check_order_transition_error(conn, repository, order_id, loader_id, "taken")

        outbox_id = repository.insert_outbox(
            conn,
            event_type="delivery.started",
            aggregate_type="delivery_order",
            aggregate_id=str(order_row["id"]),
            payload={
                "order_id": order_row["id"],
                "buyer_id": order_row["buyer_id"],
                "loader_id": order_row["loader_id"],
            },
        )
        response = DeliveryTransitionResponse(
            order=DeliveryOrderDTO.model_validate(order_row),
            outbox_event_id=outbox_id,
            idempotent_replay=False,
        )
        repository.save_idempotency(
            conn,
            idempotency_key=scoped_key,
            operation="start_delivery",
            request_hash=request_hash,
            status_code=200,
            response_body=response.model_dump(mode="json"),
        )
        return response


def complete_delivery(
    conn: Connection,
    *,
    order_id: int,
    loader_id: int,
    photo_done: str,
    comment_done: str | None,
    idempotency_key: str,
    repo: DeliveryRepository | None = None,
) -> DeliveryTransitionResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)

    repository = repo or DeliveryRepository()
    scoped_key = hashlib.sha256(f"delivery.complete:{loader_id}:{idempotency_key}".encode("utf-8")).hexdigest()
    request_hash = hashlib.sha256(
        json.dumps(
            {
                "order_id": order_id,
                "loader_id": loader_id,
                "photo_done": photo_done,
                "comment_done": comment_done,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        require_ready_role(conn, loader_id, "loader")

        existing = repository.get_idempotency(conn, scoped_key)
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise CoreError("idempotency_conflict", "Idempotency-Key already used with different payload", 409)
            cached = dict(existing["response_body"])
            cached["idempotent_replay"] = True
            return DeliveryTransitionResponse.model_validate(cached)

        order_row = repository.complete_order(
            conn,
            order_id=order_id,
            loader_id=loader_id,
            photo_done=photo_done,
            comment_done=comment_done,
        )
        if order_row is None:
            _check_order_transition_error(conn, repository, order_id, loader_id, "in_progress")

        outbox_id = repository.insert_outbox(
            conn,
            event_type="delivery.completed",
            aggregate_type="delivery_order",
            aggregate_id=str(order_row["id"]),
            payload={
                "order_id": order_row["id"],
                "buyer_id": order_row["buyer_id"],
                "loader_id": order_row["loader_id"],
                "photo_done": photo_done,
                "comment_done": comment_done,
            },
        )
        response = DeliveryTransitionResponse(
            order=DeliveryOrderDTO.model_validate(order_row),
            outbox_event_id=outbox_id,
            idempotent_replay=False,
        )
        repository.save_idempotency(
            conn,
            idempotency_key=scoped_key,
            operation="complete_delivery",
            request_hash=request_hash,
            status_code=200,
            response_body=response.model_dump(mode="json"),
        )
        return response
