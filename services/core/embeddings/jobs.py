from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from core.embeddings.backend import EmbedBusy, EmbedUnavailable, current_model_id, embed_one
from core.embeddings.text import content_hash, passage_text, vector_literal


def enqueue_product_embed(conn: Connection, product_id: int) -> None:
    conn.execute(
        """
        INSERT INTO product_embed_jobs (product_id, status, attempts, available_at, last_error, updated_at)
        VALUES (%s, 'pending', 0, NOW(), NULL, NOW())
        ON CONFLICT (product_id) DO UPDATE SET
            status = 'pending',
            available_at = NOW(),
            last_error = NULL,
            updated_at = NOW()
        """,
        (product_id,),
    )


def enqueue_missing_product_embeds(conn: Connection, *, limit: int = 50) -> int:
    model_id = current_model_id()
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT p.id
            FROM product p
            LEFT JOIN product_embedding e ON e.product_id = p.id
            LEFT JOIN product_embed_jobs j ON j.product_id = p.id AND j.status = 'pending'
            WHERE p.available IS TRUE
              AND j.product_id IS NULL
              AND (e.product_id IS NULL OR e.model_id <> %s)
            ORDER BY p.id
            LIMIT %s
            """,
            (model_id, limit),
        )
        rows = cur.fetchall()
    for row in rows:
        enqueue_product_embed(conn, int(row["id"]))
    return len(rows)


def _product_passage(row: dict[str, Any]) -> str:
    return passage_text(
        name=row.get("name"),
        description=row.get("description"),
        category=row.get("category"),
        category_two=row.get("category_two"),
        category_three=row.get("category_three"),
    )


def process_embed_jobs(conn: Connection, *, limit: int = 20) -> int:
    enqueue_missing_product_embeds(conn, limit=limit)
    now = datetime.now(timezone.utc)
    processed = 0
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT product_id FROM product_embed_jobs
            WHERE status = 'pending' AND available_at <= %s
            ORDER BY available_at, product_id
            LIMIT %s
            FOR UPDATE SKIP LOCKED
            """,
            (now, limit),
        )
        job_ids = [int(row["product_id"]) for row in cur.fetchall()]
    for product_id in job_ids:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, name, description, category, category_two, category_three
                FROM product WHERE id = %s
                """,
                (product_id,),
            )
            product = cur.fetchone()
            cur.execute(
                "SELECT content_hash, model_id FROM product_embedding WHERE product_id = %s",
                (product_id,),
            )
            existing = cur.fetchone()
        if product is None:
            conn.execute("DELETE FROM product_embed_jobs WHERE product_id = %s", (product_id,))
            continue
        text = _product_passage(dict(product))
        digest = content_hash(text)
        model_id = current_model_id()
        if existing is not None and existing["content_hash"] == digest and existing["model_id"] == model_id:
            conn.execute(
                "UPDATE product_embed_jobs SET status = 'done', last_error = NULL, updated_at = NOW() WHERE product_id = %s",
                (product_id,),
            )
            processed += 1
            continue
        try:
            vector = embed_one(text)
        except EmbedBusy:
            break
        except EmbedUnavailable as exc:
            conn.execute(
                """
                UPDATE product_embed_jobs
                SET attempts = attempts + 1,
                    available_at = %s,
                    last_error = %s,
                    updated_at = NOW()
                WHERE product_id = %s
                """,
                (now + timedelta(seconds=15), str(exc)[:500], product_id),
            )
            break
        conn.execute(
            """
            INSERT INTO product_embedding (product_id, model_id, dim, content_hash, embedding, updated_at)
            VALUES (%s, %s, 384, %s, %s::vector, NOW())
            ON CONFLICT (product_id) DO UPDATE SET
                model_id = EXCLUDED.model_id,
                dim = EXCLUDED.dim,
                content_hash = EXCLUDED.content_hash,
                embedding = EXCLUDED.embedding,
                updated_at = NOW()
            """,
            (product_id, model_id, digest, vector_literal(vector)),
        )
        conn.execute(
            "UPDATE product_embed_jobs SET status = 'done', last_error = NULL, updated_at = NOW() WHERE product_id = %s",
            (product_id,),
        )
        processed += 1
    return processed
