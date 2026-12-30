import base64
import binascii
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
from core.embeddings.jobs import enqueue_product_embed
from core.publication.repository import PublicationRepository
from core.publication.schemas import (
    OutboxClaimResponse,
    OutboxEventDTO,
    OutboxResultRequest,
    OutboxResultResponse,
    ProductDTO,
    ProductAvailabilityRequest,
    ProductFeedItemDTO,
    ProductFeedResponse,
    ProductListResponse,
    PublishProductRequest,
    PublishProductResponse,
)


_PRODUCT_PHOTO_PREFIX = "/api/v1/products/photos/"
_SAFE_PRODUCT_IMG_RE = re.compile(
    r"^img/(?!.*\.\.)[A-Za-z0-9._/-]*[A-Za-z0-9_-]\.(?:jpg|jpeg|png|webp)$",
    re.IGNORECASE,
)
_EXT_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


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
            "quantity": payload.quantity,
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
    reuse_duplicate: bool = False,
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
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (user_id,))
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

        duplicate = repository.find_duplicate(conn, user_id, payload, validated_photo)
        if duplicate is not None:
            if reuse_duplicate:
                product = repository.get_product(conn, duplicate["id"])
                if product is not None and product["outbox_event_id"] is not None:
                    return PublishProductResponse(
                        product=ProductDTO.model_validate(product),
                        outbox_event_id=product["outbox_event_id"],
                        idempotent_replay=True,
                    )
            raise CoreError("product_duplicate", "Товар уже опубликован", 409,
                            {"product_id": duplicate["id"], "name": duplicate["name"]})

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
            quantity=payload.quantity,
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
                "quantity": payload.quantity,
                "date_publication": str(product_row["date_publication"]),
                "photo": validated_photo,
            },
        )
        product_row = repository.set_product_outbox(conn, product_row["id"], outbox_id)
        enqueue_product_embed(conn, int(product_row["id"]))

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
    q: str = "",
    repo: PublicationRepository | None = None,
) -> ProductListResponse:
    repository = repo or PublicationRepository()
    rows = repository.list_user_products(conn, user_id, limit=limit, q=q)
    return ProductListResponse(items=[ProductDTO.model_validate(r) for r in rows])


def update_product_availability(
    conn: Connection, *, product_id: int, user_id: int,
    payload: ProductAvailabilityRequest, idempotency_key: str,
    repo: PublicationRepository | None = None,
) -> ProductDTO:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)
    repository = repo or PublicationRepository()
    request_hash = hashlib.sha256(json.dumps({
        "operation": "update_product_availability", "product_id": product_id,
        "user_id": user_id, **payload.model_dump(),
    }, sort_keys=True).encode()).hexdigest()
    with conn.transaction():
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"product-availability:{idempotency_key}",),
        )
        existing = repository.get_idempotency(conn, idempotency_key)
        if existing is not None:
            if existing["request_hash"] != request_hash or existing["operation"] != "update_product_availability":
                raise CoreError("idempotency_conflict", "Idempotency-Key already used with different payload", 409)
            return ProductDTO.model_validate(existing["response_body"])
        product = repository.lock_product(conn, product_id)
        if product is None:
            raise CoreError("product_not_found", "Product not found", 404, {"product_id": product_id})
        if product["user_id"] != user_id:
            raise CoreError("forbidden", "Это товар другого продавца", 403)
        changed = (product["available"] != payload.available or
                   (payload.price is not None and product["price"] != payload.price) or
                   (payload.quantity is not None and product["quantity"] != payload.quantity))
        if changed or payload.republish:
            product = repository.update_availability(conn, product_id, payload.available,
                                                     payload.price, payload.quantity, payload.republish)
            if payload.republish:
                event_id = repository.insert_outbox(conn, event_type="product.published",
                    aggregate_type="product", aggregate_id=str(product_id), payload={
                        "product_id": product_id, "user_id": user_id,
                        **{k: product[k] for k in ("name", "description", "category", "category_two", "category_three", "price", "quantity", "photo")},
                        "date_publication": str(product["date_publication"]),
                    })
                product = repository.set_product_outbox(conn, product_id, event_id)
            from core.survey.repository import invalidate_product_response_cache
            invalidate_product_response_cache(conn, product)
            enqueue_product_embed(conn, int(product_id))
        result = ProductDTO.model_validate(product)
        repository.save_idempotency(conn, idempotency_key, "update_product_availability",
                                    request_hash, 200, result.model_dump(mode="json"))
        return result


def list_product_feed(
    conn: Connection,
    *,
    cursor: int | None = None,
    limit: int = 20,
    q: str = "",
    category: str = "",
    market: str = "",
    repo: PublicationRepository | None = None,
) -> ProductFeedResponse:
    repository = repo or PublicationRepository()
    rows = repository.list_feed_products(
        conn,
        cursor=cursor,
        limit=limit + 1,
        q=q,
        category=category,
        market=market,
    )
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = int(page_rows[-1]["id"]) if has_more and page_rows else None

    items: list[ProductFeedItemDTO] = []
    for row in page_rows:
        raw_photo = (row.get("photo") or "").strip()
        if raw_photo.startswith(("http://", "https://")):
            photo_url = raw_photo
        else:
            photo_url = f"/api/v1/products/{row['id']}/photo"

        location_parts = [
            str(row[field]).strip()
            for field in ("sector", "building", "floar", "line", "place", "address")
            if row.get(field) is not None and str(row[field]).strip()
        ]
        seller_location_summary = ", ".join(location_parts) if location_parts else None

        raw_org = row.get("seller_organization")
        seller_organization = (
            str(raw_org).strip() if raw_org is not None and str(raw_org).strip() else None
        )
        raw_market = row.get("seller_market")
        seller_market = (
            str(raw_market).strip()
            if raw_market is not None and str(raw_market).strip()
            else None
        )

        items.append(
            ProductFeedItemDTO(
                id=int(row["id"]),
                user_id=int(row["user_id"]),
                name=row.get("name") or "",
                description=row.get("description") or "",
                category=row.get("category") or "",
                category_two=row.get("category_two") or "",
                category_three=row.get("category_three") or "",
                price=int(row["price"]) if row.get("price") is not None else 0,
                quantity=int(row["quantity"]) if row.get("quantity") is not None else None,
                photo_url=photo_url,
                date_publication=row.get("date_publication"),
                published_at=row.get("published_at"),
                seller_organization=seller_organization,
                seller_market=seller_market,
                seller_location_summary=seller_location_summary,
                seller_rating_avg=float(row.get("seller_rating_avg") or 0.0),
                seller_rating_count=int(row.get("seller_rating_count") or 0),
            )
        )

    categories, markets = repository.list_feed_facets(conn)
    return ProductFeedResponse(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
        categories=categories,
        markets=markets,
    )


_SAFE_DATA_URI_RE = re.compile(
    r"^data:image/(png|jpeg|jpg|webp);base64,([A-Za-z0-9+/=]+)$",
    re.IGNORECASE,
)
_MAX_DATA_URI_BYTES = 5 * 1024 * 1024


def _decode_safe_data_uri(photo: str) -> tuple[bytes, str] | None:
    match = _SAFE_DATA_URI_RE.match(photo)
    if not match:
        return None
    subtype = match.group(1).lower()
    if subtype == "jpg":
        subtype = "jpeg"
    payload_b64 = match.group(2)
    try:
        raw_bytes = base64.b64decode(payload_b64, validate=True)
    except (binascii.Error, ValueError):
        return None
    if not raw_bytes or len(raw_bytes) > _MAX_DATA_URI_BYTES:
        return None
    return raw_bytes, f"image/{subtype}"


def get_public_product_photo(
    conn: Connection,
    *,
    product_id: int,
    repo: PublicationRepository | None = None,
) -> tuple[Path | bytes, str]:
    repository = repo or PublicationRepository()
    row = repository.get_product(conn, product_id)
    if row is None or not row.get("available"):
        raise CoreError("photo_not_found", "Фото не найдено", status_code=404)

    photo = (row.get("photo") or "").strip()
    decoded = _decode_safe_data_uri(photo)
    if decoded is not None:
        return decoded

    return get_public_product_photo_file(conn, product_id=product_id, repo=repository)


def get_public_product_photo_file(
    conn: Connection,
    *,
    product_id: int,
    repo: PublicationRepository | None = None,
) -> tuple[Path, str]:
    repository = repo or PublicationRepository()
    row = repository.get_product(conn, product_id)
    if row is None or not row.get("available"):
        raise CoreError("photo_not_found", "Фото не найдено", status_code=404)

    photo = (row.get("photo") or "").strip()
    if photo.startswith(_PRODUCT_PHOTO_PREFIX):
        raw_id = photo[len(_PRODUCT_PHOTO_PREFIX) :]
        try:
            media_id = UUID(raw_id)
        except ValueError as exc:
            raise CoreError("photo_not_found", "Фото не найдено", status_code=404) from exc
        if raw_id.lower() != str(media_id):
            raise CoreError("photo_not_found", "Фото не найдено", status_code=404)
        media = repository.get_product_media(conn, media_id)
        if media is None:
            raise CoreError("photo_not_found", "Фото не найдено", status_code=404)
        media_root = Path(os.getenv("CORE_MEDIA_DIR", "/tmp/toptovar_media")).resolve()
        media_path = (media_root / media["storage_key"]).resolve()
        if not media_path.is_relative_to(media_root) or not media_path.is_file():
            raise CoreError("photo_not_found", "Фото не найдено", status_code=404)
        return media_path, str(media["content_type"])

    if "\x00" not in photo and "\\" not in photo and _SAFE_PRODUCT_IMG_RE.match(photo):
        pure = PurePosixPath(photo)
        if (
            not pure.is_absolute()
            and len(pure.parts) >= 2
            and pure.parts[0] == "img"
            and not any(part in ("", ".", "..") for part in pure.parts)
            and not pure.name.startswith(".")
        ):
            content_type = _EXT_CONTENT_TYPES.get(pure.suffix.lower())
            if content_type:
                candidate_roots: list[Path] = []
                bot_img_root = os.getenv("BOT_IMG_ROOT")
                if bot_img_root:
                    candidate_roots.append(Path(bot_img_root))
                candidate_roots.extend(
                    [
                        Path.cwd(),
                        Path.cwd() / "tgbot",
                        Path(os.getenv("CORE_MEDIA_DIR", "/tmp/toptovar_media")),
                    ]
                )
                for root in candidate_roots:
                    resolved_root = root.resolve()
                    resolved = (resolved_root / pure).resolve()
                    if resolved.is_relative_to(resolved_root) and resolved.is_file():
                        return resolved, content_type

    raise CoreError("photo_not_found", "Фото не найдено", status_code=404)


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
