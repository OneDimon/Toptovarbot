import hashlib
import json
from typing import Callable

from psycopg import Connection

from core.delivery.repository import DeliveryRepository
from core.delivery.schemas import (
    DeliveryOrderDTO,
    TakeDeliveryRequest,
    TakeDeliveryResponse,
)
from core.errors import CoreError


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

    with conn.transaction():
        existing = repository.get_idempotency(conn, idempotency_key)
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
            idempotency_key=idempotency_key,
            operation="take_delivery",
            request_hash=request_hash,
            status_code=200,
            response_body=response.model_dump(mode="json"),
        )
        return response
