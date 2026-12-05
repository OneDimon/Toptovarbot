from fastapi import APIRouter, Depends, Query, Request

from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.catalog.operations import (
    find_sellers_by_category,
    get_contacts_by_link,
    search_categories,
)
from core.catalog.schemas import (
    CategorySearchResponse,
    ContactsByLinkResponse,
    SellersByCategoryRequest,
    SellersByCategoryResponse,
)
from core.users.roles import get_role_settings, require_ready_role

internal_router = APIRouter(
    prefix="/internal/v1/catalog",
    tags=["catalog"],
    dependencies=[Depends(require_service_token)],
)
public_router = APIRouter(prefix="/api/v1/catalog", tags=["catalog"])


@internal_router.get("/categories/search", response_model=CategorySearchResponse)
def search_categories_endpoint(
    request: Request,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
) -> CategorySearchResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return search_categories(conn, query=q, limit=limit)


@internal_router.post("/sellers/search", response_model=SellersByCategoryResponse)
def search_sellers_endpoint(
    payload: SellersByCategoryRequest,
    request: Request,
) -> SellersByCategoryResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return find_sellers_by_category(conn, payload=payload)


@internal_router.get("/contacts", response_model=ContactsByLinkResponse)
def get_contacts_endpoint(
    request: Request,
    link: str = Query(..., min_length=1, max_length=255),
) -> ContactsByLinkResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return get_contacts_by_link(conn, link=link)


@public_router.get("/categories/search", response_model=CategorySearchResponse)
def public_search_categories(
    request: Request,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    category_one: str = Query(default="", max_length=200),
    category_two: str = Query(default="", max_length=200),
    session: SessionUser = Depends(get_current_session),
) -> CategorySearchResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        settings = get_role_settings(conn, session.user_id)
        if not (settings.buyer.ready or settings.seller.ready):
            require_ready_role(conn, session.user_id, "buyer")
        return search_categories(conn, query=q, limit=limit, category_one=category_one, category_two=category_two)


@public_router.post(
    "/sellers/search",
    response_model=SellersByCategoryResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_search_sellers(
    payload: SellersByCategoryRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SellersByCategoryResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        return find_sellers_by_category(
            conn, payload=payload.model_copy(update={"buyer_id": session.user_id})
        )


@public_router.get("/contacts", response_model=ContactsByLinkResponse)
def public_get_contacts(
    request: Request,
    link: str = Query(..., min_length=1, max_length=255),
    session: SessionUser = Depends(get_current_session),
) -> ContactsByLinkResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        return get_contacts_by_link(conn, link=link, buyer_id=session.user_id)


router = APIRouter()
router.include_router(internal_router)
router.include_router(public_router)
