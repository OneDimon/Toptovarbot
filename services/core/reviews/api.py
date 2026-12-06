from fastapi import APIRouter, Depends, Header, Query, Request

from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.reviews.operations import create_review, get_public_profile, list_user_reviews
from core.reviews.schemas import (
    CreateReviewRequest,
    CreateReviewResponse,
    PublicProfileDTO,
    ReviewListResponse,
    ReviewRoleFilter,
)

public_router = APIRouter(prefix="/api/v1", tags=["reviews"])
internal_router = APIRouter(
    prefix="/internal/v1",
    tags=["reviews"],
    dependencies=[Depends(require_service_token)],
)


@public_router.post(
    "/reviews",
    status_code=201,
    response_model=CreateReviewResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_create_review(
    payload: CreateReviewRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> CreateReviewResponse:
    with request.app.state.db_pool.connection() as conn:
        return create_review(conn, author_id=session.user_id, payload=payload, idempotency_key=idempotency_key)


@public_router.get("/users/{user_id}/profile", response_model=PublicProfileDTO)
def public_get_user_profile(
    user_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> PublicProfileDTO:
    with request.app.state.db_pool.connection() as conn:
        return get_public_profile(conn, user_id)


@public_router.get("/users/{user_id}/reviews", response_model=ReviewListResponse)
def public_list_user_reviews(
    user_id: int,
    request: Request,
    role: ReviewRoleFilter = "all",
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    session: SessionUser = Depends(get_current_session),
) -> ReviewListResponse:
    with request.app.state.db_pool.connection() as conn:
        return list_user_reviews(conn, user_id, role_filter=role, page=page, limit=limit)


@internal_router.post("/reviews", status_code=201, response_model=CreateReviewResponse)
def internal_create_review(
    payload: CreateReviewRequest,
    request: Request,
    author_id: int = Header(alias="X-TT-Acting-User", gt=0),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> CreateReviewResponse:
    with request.app.state.db_pool.connection() as conn:
        return create_review(conn, author_id=author_id, payload=payload, idempotency_key=idempotency_key)


@internal_router.get("/users/{user_id}/profile", response_model=PublicProfileDTO)
def internal_get_user_profile(user_id: int, request: Request) -> PublicProfileDTO:
    with request.app.state.db_pool.connection() as conn:
        return get_public_profile(conn, user_id)


@internal_router.get("/users/{user_id}/reviews", response_model=ReviewListResponse)
def internal_list_user_reviews(
    user_id: int,
    request: Request,
    role: ReviewRoleFilter = "all",
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
) -> ReviewListResponse:
    with request.app.state.db_pool.connection() as conn:
        return list_user_reviews(conn, user_id, role_filter=role, page=page, limit=limit)
