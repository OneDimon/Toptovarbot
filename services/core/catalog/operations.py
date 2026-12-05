from datetime import datetime
import hashlib

from psycopg import Connection

from core.catalog.repository import CatalogRepository
from core.catalog.schemas import (
    CategoryItem,
    CategorySearchResponse,
    ContactsByLinkResponse,
    SellerContactItem,
    SellersByCategoryRequest,
    SellersByCategoryResponse,
)


def _category_hash(cat1: str, cat2: str, cat3: str) -> str:
    raw = f"{cat1}->{cat2}->{cat3}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def search_categories(
    conn: Connection,
    query: str = "",
    limit: int = 50,
    repo: CatalogRepository | None = None,
    *, category_one: str = "", category_two: str = "",
) -> CategorySearchResponse:
    repository = repo or CatalogRepository()
    rows = repository.search_categories(
        conn, query=query, limit=limit, category_one=category_one, category_two=category_two,
    )
    items = [
        CategoryItem(
            id=row.get("id"),
            category_one=row["category_one"] or "",
            category_two=row["category_two"] or "",
            category_three=row["category_three"] or "",
            hash=_category_hash(
                row["category_one"] or "",
                row["category_two"] or "",
                row["category_three"] or "",
            ),
        )
        for row in rows
    ]
    return CategorySearchResponse(items=items)


def find_sellers_by_category(
    conn: Connection,
    payload: SellersByCategoryRequest,
    repo: CatalogRepository | None = None,
) -> SellersByCategoryResponse:
    repository = repo or CatalogRepository()
    matches = repository.find_seller_category_matches(
        conn,
        category_one=payload.category_one,
        category_two=payload.category_two,
        category_three=payload.category_three,
    )
    categories_by_seller = {row["user_id"]: row["matched_categories"] for row in matches}
    seller_ids = list(categories_by_seller)
    seller_rows = repository.get_sellers_with_contacts(conn, seller_ids)
    sellers = [
        SellerContactItem(**row, matched_categories=categories_by_seller[row["user_id"]])
        for row in seller_rows
    ]

    link: str | None = None
    if payload.save_history and payload.buyer_id is not None:
        str_ids = ",".join(str(uid) for uid in seller_ids)
        date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        link = hashlib.md5((date_str + str_ids).encode("utf-8")).hexdigest()
        cat_label = (
            payload.category_three.strip()
            or payload.category_two.strip()
            or payload.category_one.strip()
        )
        with conn.transaction():
            repository.save_search_history(
                conn,
                buyer_id=payload.buyer_id,
                category_three=cat_label,
                result_ids=str_ids,
                link=link,
            )

    return SellersByCategoryResponse(sellers=sellers, link=link)


def get_contacts_by_link(
    conn: Connection,
    link: str,
    repo: CatalogRepository | None = None,
    *,
    buyer_id: int | None = None,
) -> ContactsByLinkResponse:
    repository = repo or CatalogRepository()
    record = repository.get_search_by_link(conn, link=link, buyer_id=buyer_id)
    if record is None:
        return ContactsByLinkResponse(link=link, category=None, sellers=[])

    raw_result = (record.get("result") or "").strip()
    user_ids = [
        int(part.strip())
        for part in raw_result.split(",")
        if part.strip().isdigit()
    ]
    seller_rows = repository.get_sellers_with_contacts(conn, user_ids)
    sellers = [SellerContactItem(**row) for row in seller_rows]
    return ContactsByLinkResponse(
        link=link,
        category=record.get("category"),
        sellers=sellers,
    )
