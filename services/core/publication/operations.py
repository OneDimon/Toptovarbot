from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urlparse
from uuid import UUID

from psycopg import Connection

from core.errors import CoreError
from core.publication.repository import PublicationRepository
from core.publication.schemas import (
    OutboxClaimResponse,
    OutboxEventDTO,
    OutboxResultRequest,
    OutboxResultResponse,
    ProductDTO,
    ProductListResponse,
    PublishProductRequest,
    PublishProductResponse,
)


_PRODUCT_PHOTO_PREFIX = "/api/v1/products/photos/"
_SAFE_PRODUCT_IMG_RE = re.compile(
    r"^img/(?!.*\.\.)[A-Za-z0-9._/-]*[A-Za-z0-9_-]\.(?:jpg|jpeg|png|webp)$",
    re.IGNORECASE,
)


def _validate_product_photo(conn: Connection, user_id: int, photo: str) -> str:
    cleaned = (photo or "").strip()
    if not cleaned or any(ch.isspace() for ch in cleaned):
        raise CoreError(
            code="invalid_photo",
            message="Invalid product photo",
            status_code=422,
        )

    if cleaned.startswith(_PRODUCT_PHOTO_PREFIX):
        raw_id = cleaned[len(_PRODUCT_PHOTO_PREFIX) :]
        try:
            media_id = UUID(raw_id)
        except ValueError as exc:
            raise CoreError(
                code="invalid_photo",
                message="Invalid product photo",
                status_code=422,
            ) from exc
        if raw_id.lower() != str(media_id):
            raise CoreError(
                code="invalid_photo",
                message="Invalid product photo",
                status_code=422,
            )
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT storage_key
                FROM core_media
                WHERE id = %s
                  AND owner_user_id = %s
                  AND starts_with(storage_key, 'product/')
                """,
                (media_id, user_id),
            )
            media_row = cur.fetchone()
        if media_row is None:
            raise CoreError(
                code="invalid_photo",
                message="Invalid product photo",
                status_code=422,
            )
        configured_media_dir = os.getenv("CORE_MEDIA_DIR")
        if configured_media_dir:
            media_root = Path(configured_media_dir).resolve()
            media_path = (media_root / media_row["storage_key"]).resolve()
            if not media_path.is_relative_to(media_root) or not media_path.is_file():
                raise CoreError(
                    code="invalid_photo",
                    message="Invalid product photo",
                    status_code=422,
                )
        return f"{_PRODUCT_PHOTO_PREFIX}{media_id}"

    if "\\" not in cleaned and _SAFE_PRODUCT_IMG_RE.match(cleaned):
        pure = PurePosixPath(cleaned)
        if (
            not pure.is_absolute()
            and len(pure.parts) >= 2
            and pure.parts[0] == "img"
            and not any(part in ("", ".", "..") for part in pure.parts)
            and not pure.name.startswith(".")
        ):
            return cleaned

    if cleaned.startswith(("http://", "https://")) and len(cleaned) > 12:
        parsed = urlparse(cleaned)
        if parsed.netloc:
            return cleaned

    raise CoreError(
        code="invalid_photo",
        message="Invalid product photo",
        status_code=422,
    )


def _hash_request(user_id: int, payload: PublishProductRequest) -> str:
    canonical = json.dumps(
        {
            "user_id": user_id,
            "name": payload.name,
            "description": payload.description,
            "category": payload.category,
            "category_two": payload.category_two,
            "category_three": payload.category_three,
            "price": payload.price,
            "photo": payload.photo,
        },
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _has_active_subscription(sub_row: dict | None) -> bool:
    if not sub_row or not sub_row.get("subscription"):
        return False
    end_dt = sub_row.get("date_end_subscription")
    if end_dt is None:
        return True
    return end_dt >= datetime.now()


def publish_product(
    conn: Connection,
    *,
    user_id: int,
    payload: PublishProductRequest,
    idempotency_key: str,
    repo: PublicationRepository | None = None,
) -> PublishProductResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError(
            code="missing_idempotency_key",
            message="Idempotency-Key header is required",
            status_code=400,
        )

    repository = repo or PublicationRepository()
    request_hash = _hash_request(user_id, payload)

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
            return PublishProductResponse.model_validate(cached)

        validated_photo = _validate_product_photo(conn, user_id, payload.photo)

        sub_row = repository.get_user_subscription(conn, user_id)
        if not _has_active_subscription(sub_row):
            today_count = repository.count_user_products_today(conn, user_id)
            if today_count >= 1:
                raise CoreError(
                    code="daily_limit_exceeded",
                    message="Вы уже публиковали свой товар сегодня! Оплатите подписку или приходите завтра.",
                    status_code=429,
                )

        product_row = repository.insert_product(
            conn,
            user_id=user_id,
            name=payload.name,
            description=payload.description,
            category=payload.category,
            category_two=payload.category_two,
            category_three=payload.category_three,
            price=payload.price,
            photo=validated_photo,
            publication_status="queued",
        )

        outbox_id = repository.insert_outbox(
            conn,
            event_type="product.published",
            aggregate_type="product",
            aggregate_id=str(product_row["id"]),
            payload={
                "product_id": product_row["id"],
                "user_id": user_id,
                "name": payload.name,
                "description": payload.description,
                "category": payload.category,
                "category_two": payload.category_two,
                "category_three": payload.category_three,
                "price": payload.price,
                "photo": validated_photo,
            },
        )
        product_row = repository.set_product_outbox(conn, product_row["id"], outbox_id)

        response = PublishProductResponse(
            product=ProductDTO.model_validate(product_row),
            outbox_event_id=outbox_id,
            idempotent_replay=False,
        )
        repository.save_idempotency(
            conn,
            idempotency_key=idempotency_key,
            operation="publish_product",
            request_hash=request_hash,
            status_code=200,
            response_body=response.model_dump(mode="json"),
        )
        return response


def get_product(
    conn: Connection,
    *,
    product_id: int,
    repo: PublicationRepository | None = None,
) -> ProductDTO:
    repository = repo or PublicationRepository()
    row = repository.get_product(conn, product_id)
    if row is None:
        raise CoreError(
            code="product_not_found",
            message="Product not found",
            status_code=404,
            details={"product_id": product_id},
        )
    return ProductDTO.model_validate(row)


def list_user_products(
    conn: Connection,
    *,
    user_id: int,
    limit: int = 50,
    repo: PublicationRepository | None = None,
) -> ProductListResponse:
    repository = repo or PublicationRepository()
    rows = repository.list_user_products(conn, user_id, limit=limit)
    return ProductListResponse(items=[ProductDTO.model_validate(r) for r in rows])


def claim_outbox(
    conn: Connection,
    *,
    limit: int = 10,
    repo: PublicationRepository | None = None,
) -> OutboxClaimResponse:
    repository = repo or PublicationRepository()
    with conn.transaction():
        rows = repository.claim_outbox_events(conn, limit=limit)
    return OutboxClaimResponse(events=[OutboxEventDTO.model_validate(r) for r in rows])


def report_outbox_result(
    conn: Connection,
    *,
    event_id: int,
    payload: OutboxResultRequest,
    repo: PublicationRepository | None = None,
) -> OutboxResultResponse:
    repository = repo or PublicationRepository()
    with conn.transaction():
        row = repository.mark_outbox_result(
            conn,
            event_id=event_id,
            status=payload.status,
            error=payload.error,
            retry_delay_seconds=payload.retry_delay_seconds,
        )
        if row is None:
            raise CoreError(
                code="outbox_event_not_found",
                message="Outbox event not found",
                status_code=404,
                details={"event_id": event_id},
            )
    return OutboxResultResponse(event=OutboxEventDTO.model_validate(row))
