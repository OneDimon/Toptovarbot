import os
from uuid import uuid4

import psycopg
import pytest
from psycopg.rows import dict_row

from core.embeddings.jobs import enqueue_product_embed, process_embed_jobs
from core.migrate import apply_migrations
from core.survey.operations import create_survey
from core.survey.schemas import CreateSurveyRequest


BOT_TOKEN = "test-vector-survey-bot-token"
BUYER = 994001001
SELLER_A = 994001002
SELLER_B = 994001003
SELLER_FAR = 994001004


def _dsn():
    dsn = os.getenv("CORE_TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test")
    assert dsn.rsplit("/", 1)[-1].split("?", 1)[0] == "toptovar_test"
    return dsn


def _insert_product(conn, user_id: int, name: str, category_three: str, available: bool = True) -> int:
    row = conn.execute(
        """
        INSERT INTO product (
            user_id, name, description, category, category_two, category_three,
            price, photo, date_publication, available, publication_status
        )
        VALUES (%s, %s, %s, 'Электроника', 'Смартфоны и связь', %s,
                1000, 'img/a.jpg', CURRENT_DATE, %s, 'published')
        RETURNING id
        """,
        (user_id, name, name, category_three, available),
    ).fetchone()
    return int(row["id"] if isinstance(row, dict) else row[0])


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("CORE_EMBED_BACKEND", "fake")
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-22T10:00:00+00:00")
    dsn = _dsn()
    apply_migrations(dsn)
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        for user_id in (BUYER, SELLER_A, SELLER_B, SELLER_FAR):
            conn.execute(
                """INSERT INTO users (user_id, city, tfone, offerta, active_role, rights)
                VALUES (%s, 'Москва', '+79990001122', TRUE, 'buyer', 'user')
                ON CONFLICT (user_id) DO UPDATE SET city = EXCLUDED.city""",
                (user_id,),
            )
        conn.execute("DELETE FROM product WHERE user_id = ANY(%s)", ([BUYER, SELLER_A, SELLER_B, SELLER_FAR],))
        conn.execute(
            "UPDATE core_vector_search_settings SET similarity_threshold=0.60, match_limit=50 WHERE id=1"
        )
        conn.execute(
            "UPDATE core_survey_settings SET start_time='06:00', end_time='18:00' WHERE id=1"
        )
        conn.commit()
    yield dsn
    with psycopg.connect(dsn) as conn:
        conn.execute("DELETE FROM core_surveys WHERE buyer_id = %s", (BUYER,))
        conn.execute("DELETE FROM product WHERE user_id = ANY(%s)", ([BUYER, SELLER_A, SELLER_B, SELLER_FAR],))
        conn.execute(
            "UPDATE core_vector_search_settings SET similarity_threshold=0.60, match_limit=50 WHERE id=1"
        )
        conn.commit()


def _seed_catalog(dsn: str) -> None:
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        ids = [
            _insert_product(conn, SELLER_A, "Смартфон Xiaomi Redmi Note 13 Pro", "Смартфоны"),
            _insert_product(conn, SELLER_B, "Xiaomi Redmi Note 13 Pro 8/256 чёрный", "Смартфоны"),
            _insert_product(conn, SELLER_FAR, "Автомобильные коврики резиновые", "Автомобильные коврики"),
            _insert_product(conn, BUYER, "Смартфон Xiaomi Redmi Note 13 Pro", "Смартфоны"),
            _insert_product(conn, SELLER_A, "Смартфон Xiaomi Redmi Note 13 Pro снятый", "Смартфоны", False),
        ]
        for product_id in ids:
            enqueue_product_embed(conn, product_id)
        process_embed_jobs(conn, limit=20)
        conn.commit()


def _create(dsn: str, name: str) -> int:
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        survey = create_survey(
            conn,
            buyer_id=BUYER,
            payload=CreateSurveyRequest(
                category_id=None,
                category_name="Смартфоны",
                product_name=name,
                photo_url="https://example.test/vector.jpg",
                status="active",
            ),
        )
        conn.commit()
        return survey.id


def _assigned(dsn: str, survey_id: int) -> set[int]:
    with psycopg.connect(dsn) as conn:
        rows = conn.execute(
            "SELECT seller_id FROM core_survey_assignments WHERE survey_id = %s",
            (survey_id,),
        ).fetchall()
        return {int(row[0]) for row in rows}


def test_similar_products_assign_both_sellers_and_skip_self(env):
    _seed_catalog(env)
    survey_id = _create(env, "Смартфон Xiaomi Redmi Note 13 Pro")
    assigned = _assigned(env, survey_id)
    assert SELLER_A in assigned
    assert SELLER_B in assigned
    assert SELLER_FAR not in assigned
    assert BUYER not in assigned


def test_unavailable_product_does_not_assign_by_itself(env):
    with psycopg.connect(env, row_factory=dict_row) as conn:
        product_id = _insert_product(
            conn, SELLER_A, "Смартфон Xiaomi Redmi Note 13 Pro", "Смартфоны", False
        )
        enqueue_product_embed(conn, product_id)
        process_embed_jobs(conn, limit=5)
        conn.commit()
    survey_id = _create(env, "Смартфон Xiaomi Redmi Note 13 Pro")
    assert SELLER_A not in _assigned(env, survey_id)


def test_admin_limit_and_threshold_apply_to_next_survey(env):
    _seed_catalog(env)
    with psycopg.connect(env) as conn:
        conn.execute(
            "UPDATE core_vector_search_settings SET similarity_threshold=0.99, match_limit=1 WHERE id=1"
        )
        conn.commit()
    survey_id = _create(env, "совершенно другой запрос про полку")
    assert _assigned(env, survey_id) == set()


def test_busy_model_queues_search_and_outbox_completes_it(env, monkeypatch):
    _seed_catalog(env)
    monkeypatch.setenv("CORE_EMBED_FORCE_BUSY", "1")
    survey_id = _create(env, "Смартфон Xiaomi Redmi Note 13 Pro")
    assert _assigned(env, survey_id) == set()
    with psycopg.connect(env) as conn:
        pending = conn.execute(
            "SELECT 1 FROM core_survey_search_jobs WHERE survey_id = %s",
            (survey_id,),
        ).fetchone()
        assert pending is not None
    monkeypatch.delenv("CORE_EMBED_FORCE_BUSY", raising=False)
    from core.survey.operations import process_survey_outbox
    with psycopg.connect(env, row_factory=dict_row) as conn:
        process_survey_outbox(conn)
        conn.commit()
    assigned = _assigned(env, survey_id)
    assert SELLER_A in assigned
    assert SELLER_B in assigned


def test_repeat_active_survey_does_not_duplicate_assignments(env):
    _seed_catalog(env)
    first = _create(env, "Смартфон Xiaomi Redmi Note 13 Pro")
    second = _create(env, "Смартфон Xiaomi Redmi Note 13 Pro")
    assert first == second
    with psycopg.connect(env) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM core_survey_assignments WHERE survey_id = %s",
            (first,),
        ).fetchone()[0]
        distinct = conn.execute(
            "SELECT COUNT(DISTINCT seller_id) FROM core_survey_assignments WHERE survey_id = %s",
            (first,),
        ).fetchone()[0]
        assert count == distinct


def test_match_limit_caps_ranked_products(env):
    with psycopg.connect(env, row_factory=dict_row) as conn:
        conn.execute(
            "UPDATE core_vector_search_settings SET similarity_threshold=0.00, match_limit=2 WHERE id=1"
        )
        ids = []
        for index, seller in enumerate((SELLER_A, SELLER_B, SELLER_FAR), start=1):
            ids.append(_insert_product(conn, seller, f"Полка настенная {index}", "Полки"))
        for product_id in ids:
            enqueue_product_embed(conn, product_id)
        process_embed_jobs(conn, limit=10)
        conn.commit()
    survey_id = _create(env, "Полка настенная 1")
    assigned = _assigned(env, survey_id)
    assert len(assigned) <= 2
