import os
from uuid import uuid4

import psycopg
import pytest
from psycopg.rows import dict_row

from core.embeddings.backend import fake_embed
from core.embeddings.jobs import enqueue_product_embed, process_embed_jobs
from core.embeddings.text import DIM, content_hash, passage_text
from core.migrate import apply_migrations


SELLER = 993001001


def _dsn():
    dsn = os.getenv("CORE_TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test")
    assert dsn.rsplit("/", 1)[-1].split("?", 1)[0] == "toptovar_test"
    return dsn


@pytest.fixture(autouse=True)
def schema(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("CORE_EMBED_BACKEND", "fake")
    apply_migrations(_dsn())
    with psycopg.connect(_dsn()) as conn:
        conn.execute("INSERT INTO users (user_id) VALUES (%s) ON CONFLICT DO NOTHING", (SELLER,))
        conn.execute("DELETE FROM product WHERE user_id = %s", (SELLER,))
        conn.commit()
    yield
    with psycopg.connect(_dsn()) as conn:
        conn.execute("DELETE FROM product WHERE user_id = %s", (SELLER,))
        conn.commit()


def _insert_product(name: str, description: str = "описание") -> int:
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        row = conn.execute(
            """
            INSERT INTO product (
                user_id, name, description, category, category_two, category_three,
                price, photo, date_publication, available, publication_status
            )
            VALUES (%s, %s, %s, 'Электроника', 'Смартфоны и связь', 'Смартфоны',
                    1000, 'img/a.jpg', CURRENT_DATE, TRUE, 'published')
            RETURNING id
            """,
            (SELLER, name, description),
        ).fetchone()
        conn.commit()
        return int(row["id"])


def test_fake_embed_is_stable_and_384d():
    first = fake_embed("query: Смартфон Xiaomi")
    second = fake_embed("query: Смартфон Xiaomi")
    assert len(first) == DIM
    assert first == second
    assert all(value == value for value in first)


def test_publish_job_creates_embedding_and_repeat_is_idempotent():
    product_id = _insert_product("Смартфон Xiaomi Redmi Note 13 Pro")
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        enqueue_product_embed(conn, product_id)
        conn.commit()
        assert process_embed_jobs(conn, limit=5) >= 1
        conn.commit()
        row = conn.execute(
            "SELECT model_id, dim, content_hash FROM product_embedding WHERE product_id = %s",
            (product_id,),
        ).fetchone()
        assert row is not None
        assert row["dim"] == 384
        text = passage_text(
            name="Смартфон Xiaomi Redmi Note 13 Pro",
            description="описание",
            category="Электроника",
            category_two="Смартфоны и связь",
            category_three="Смартфоны",
        )
        assert row["content_hash"] == content_hash(text)
        enqueue_product_embed(conn, product_id)
        conn.commit()
        process_embed_jobs(conn, limit=5)
        conn.commit()
        count = conn.execute(
            "SELECT COUNT(*) AS n FROM product_embedding WHERE product_id = %s",
            (product_id,),
        ).fetchone()["n"]
        assert count == 1


def test_description_change_updates_hash():
    product_id = _insert_product("Худи оверсайз", "старое описание")
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        enqueue_product_embed(conn, product_id)
        process_embed_jobs(conn, limit=5)
        conn.commit()
        before = conn.execute(
            "SELECT content_hash FROM product_embedding WHERE product_id = %s",
            (product_id,),
        ).fetchone()["content_hash"]
        conn.execute("UPDATE product SET description = %s WHERE id = %s", ("новое описание худи", product_id))
        enqueue_product_embed(conn, product_id)
        process_embed_jobs(conn, limit=5)
        conn.commit()
        after = conn.execute(
            "SELECT content_hash FROM product_embedding WHERE product_id = %s",
            (product_id,),
        ).fetchone()["content_hash"]
        assert after != before


def test_sql_like_product_name_does_not_break_embed():
    product_id = _insert_product("'; DROP TABLE product; --")
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        enqueue_product_embed(conn, product_id)
        process_embed_jobs(conn, limit=5)
        conn.commit()
        exists = conn.execute("SELECT to_regclass('public.product') AS name").fetchone()["name"]
        assert exists == "product"
        row = conn.execute(
            "SELECT product_id FROM product_embedding WHERE product_id = %s",
            (product_id,),
        ).fetchone()
        assert row is not None


def test_embed_busy_leaves_job_pending(monkeypatch):
    product_id = _insert_product(f"Товар {uuid4().hex}")
    monkeypatch.setenv("CORE_EMBED_FORCE_BUSY", "1")
    with psycopg.connect(_dsn(), row_factory=dict_row) as conn:
        enqueue_product_embed(conn, product_id)
        conn.commit()
        process_embed_jobs(conn, limit=5)
        conn.commit()
        job = conn.execute(
            "SELECT status FROM product_embed_jobs WHERE product_id = %s",
            (product_id,),
        ).fetchone()
        embedding = conn.execute(
            "SELECT product_id FROM product_embedding WHERE product_id = %s",
            (product_id,),
        ).fetchone()
        assert job["status"] == "pending"
        assert embedding is None
