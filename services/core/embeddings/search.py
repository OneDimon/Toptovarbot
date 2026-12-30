from __future__ import annotations

from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from core.embeddings.backend import current_model_id, embed_one
from core.embeddings.jobs import process_embed_jobs
from core.embeddings.settings import get_vector_search_settings
from core.embeddings.text import query_text, vector_literal


def _category_path(conn: Connection, category_id: int | None, category_name: str | None) -> str:
    if category_id is not None:
        row = conn.execute(
            """
            SELECT category_one, category_two, category_three
            FROM categories_product WHERE id = %s
            """,
            (category_id,),
        ).fetchone()
        if row is not None:
            data = dict(row)
            return " / ".join(
                part.strip()
                for part in (
                    data.get("category_one") or "",
                    data.get("category_two") or "",
                    data.get("category_three") or "",
                )
                if part and str(part).strip()
            )
    return (category_name or "").strip()


def find_sellers_by_vectors(
    conn: Connection,
    *,
    buyer_id: int,
    product_name: str,
    category_id: int | None,
    category_name: str | None,
) -> list[int]:
    process_embed_jobs(conn, limit=20)
    settings = get_vector_search_settings(conn, lock=True)
    text = query_text(
        product_name=product_name,
        category_path=_category_path(conn, category_id, category_name),
    )
    vector = embed_one(text)
    literal = vector_literal(vector)
    model_id = current_model_id()
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT p.user_id AS seller_id,
                   1 - (e.embedding <=> %s::vector) AS score
            FROM product_embedding e
            JOIN product p ON p.id = e.product_id
            WHERE p.available IS TRUE
              AND p.user_id <> %s
              AND e.model_id = %s
              AND 1 - (e.embedding <=> %s::vector) >= %s
            ORDER BY e.embedding <=> %s::vector, p.id
            LIMIT %s
            """,
            (
                literal,
                buyer_id,
                model_id,
                literal,
                settings.similarity_threshold,
                literal,
                settings.match_limit,
            ),
        )
        rows = cur.fetchall()
    sellers: list[int] = []
    seen: set[int] = set()
    for row in rows:
        seller_id = int(row["seller_id"])
        if seller_id in seen:
            continue
        seen.add(seller_id)
        sellers.append(seller_id)
    return sellers


def enqueue_survey_search(conn: Connection, survey_id: int) -> None:
    conn.execute(
        """
        INSERT INTO core_survey_search_jobs (survey_id)
        VALUES (%s)
        ON CONFLICT (survey_id) DO NOTHING
        """,
        (survey_id,),
    )


def pending_search_survey_ids(conn: Connection) -> list[int]:
    rows = conn.execute(
        "SELECT survey_id FROM core_survey_search_jobs ORDER BY created_at, survey_id"
    ).fetchall()
    return [int(row["survey_id"] if isinstance(row, dict) else row[0]) for row in rows]
