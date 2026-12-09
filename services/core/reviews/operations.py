import hashlib
import json

from psycopg import Connection
from psycopg.errors import UniqueViolation

from core.errors import CoreError
from core.reviews.repository import ReviewsRepository
from core.reviews.schemas import (
    CreateReviewRequest,
    CreateReviewResponse,
    PublicProfileDTO,
    RatingSummaryDTO,
    ReviewDTO,
    ReviewListResponse,
    ReviewRoleFilter,
)


def _resolve_interaction(
    conn: Connection,
    repository: ReviewsRepository,
    author_id: int,
    interaction_type: str,
    interaction_ref: int,
) -> tuple[int, str]:
    if interaction_type in ("delivery_done", "loader_rates_buyer"):
        order = repository.get_delivery_order(conn, interaction_ref)
        if order is None:
            raise CoreError("interaction_not_found", "Заявка на отгрузку не найдена", 404)
        if order["status"] != "done":
            raise CoreError("interaction_not_completed", "Отзыв можно оставить только после завершения отгрузки", 409)
        if interaction_type == "delivery_done":
            if author_id not in (order["buyer_id"], order["seller_id"]):
                raise CoreError("forbidden", "Вы не являетесь участником этой отгрузки", 403)
            if not order["loader_id"]:
                raise CoreError("interaction_not_completed", "Грузчик не назначен", 409)
            return int(order["loader_id"]), "loader"
        else:
            if author_id != order["loader_id"]:
                raise CoreError("forbidden", "Вы не являетесь исполнителем этой отгрузки", 403)
            return int(order["buyer_id"]), "buyer"

    survey = repository.get_survey_interaction(conn, interaction_ref, author_id)
    if survey is None:
        raise CoreError("interaction_not_found", "Взаимодействие с продавцом не найдено", 404)
    if author_id != survey["buyer_id"]:
        raise CoreError("forbidden", "Вы не являетесь участником этого запроса", 403)
    return int(survey["seller_id"]), "seller"


def create_review(
    conn: Connection,
    *,
    author_id: int,
    payload: CreateReviewRequest,
    idempotency_key: str,
    repo: ReviewsRepository | None = None,
) -> CreateReviewResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)

    repository = repo or ReviewsRepository()
    scoped_key = hashlib.sha256(f"review.create:{author_id}:{idempotency_key}".encode("utf-8")).hexdigest()
    request_hash = hashlib.sha256(
        json.dumps(
            {
                "author_id": author_id,
                "interaction_type": payload.interaction_type,
                "interaction_ref": payload.interaction_ref,
                "rating": payload.rating,
                "review_text": payload.review_text,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        existing = repository.get_idempotency(conn, scoped_key)
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise CoreError("idempotency_conflict", "Idempotency-Key already used with different payload", 409)
            cached = dict(existing["response_body"])
            cached["idempotent_replay"] = True
            return CreateReviewResponse.model_validate(cached)

        target_id, target_role = _resolve_interaction(
            conn, repository, author_id, payload.interaction_type, payload.interaction_ref
        )
        if target_id == author_id:
            raise CoreError("self_review_forbidden", "Нельзя оставить отзыв самому себе", 400)

        try:
            row = repository.insert_review(
                conn,
                author_id=author_id,
                target_id=target_id,
                rating=payload.rating,
                review_text=payload.review_text or None,
                interaction_type=payload.interaction_type,
                interaction_ref=payload.interaction_ref,
                target_role=target_role,
            )
        except UniqueViolation as exc:
            raise CoreError("review_already_exists", "Вы уже оставили отзыв об этом взаимодействии", 409) from exc

        repository.recalculate_rating_cache(conn, target_id)
        response = CreateReviewResponse(review=ReviewDTO.model_validate(row), idempotent_replay=False)
        repository.save_idempotency(
            conn,
            scoped_key,
            "create_review",
            request_hash,
            201,
            response.model_dump(mode="json"),
        )
        return response


def get_public_profile(
    conn: Connection,
    target_user_id: int,
    repo: ReviewsRepository | None = None,
) -> PublicProfileDTO:
    repository = repo or ReviewsRepository()
    user = repository.get_public_user(conn, target_user_id)
    if user is None:
        raise CoreError("user_not_found", "Пользователь не найден", 404)
    cache = repository.get_rating_cache(conn, target_user_id)
    rating = RatingSummaryDTO.model_validate(cache) if cache else RatingSummaryDTO()
    ver_row = conn.execute(
        "SELECT COALESCE(BOOL_OR(verified), FALSE) AS is_verified FROM location WHERE user_id = %s",
        (target_user_id,),
    ).fetchone()
    is_verified = bool(ver_row["is_verified"]) if ver_row else False
    return PublicProfileDTO(
        user_id=int(user["user_id"]),
        name=user.get("name"),
        city=user.get("city"),
        organization=user.get("organization"),
        is_verified_seller=is_verified,
        rating=rating,
    )


def list_user_reviews(
    conn: Connection,
    target_user_id: int,
    *,
    role_filter: ReviewRoleFilter = "all",
    page: int = 1,
    limit: int = 10,
    repo: ReviewsRepository | None = None,
) -> ReviewListResponse:
    repository = repo or ReviewsRepository()
    offset = (page - 1) * limit
    rows, total = repository.list_reviews(conn, target_user_id, role_filter=role_filter, limit=limit, offset=offset)
    return ReviewListResponse(
        items=[ReviewDTO.model_validate(r) for r in rows],
        total=total,
        page=page,
        limit=limit,
        has_next=(offset + len(rows)) < total,
    )
