from fastapi import APIRouter, Depends, Query, Request

from core.auth import require_service_token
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

router = APIRouter(
    prefix="/internal/v1/catalog",
    tags=["catalog"],
    dependencies=[Depends(require_service_token)],
)


@router.get("/categories/search", response_model=CategorySearchResponse)
def search_categories_endpoint(
    request: Request,
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
) -> CategorySearchResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return search_categories(conn, query=q, limit=limit)


@router.post("/sellers/search", response_model=SellersByCategoryResponse)
def search_sellers_endpoint(
    payload: SellersByCategoryRequest,
    request: Request,
) -> SellersByCategoryResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return find_sellers_by_category(conn, payload=payload)


@router.get("/contacts", response_model=ContactsByLinkResponse)
def get_contacts_endpoint(
    request: Request,
    link: str = Query(..., min_length=1, max_length=255),
) -> ContactsByLinkResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return get_contacts_by_link(conn, link=link)
