import os
from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
from psycopg.rows import dict_row
import pytest

from core.catalog.api import router as catalog_router
from core.app import create_app
from core.catalog.operations import (
    find_sellers_by_category,
    get_contacts_by_link,
    search_categories,
)
from core.catalog.schemas import SellersByCategoryRequest
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv(
            "CORE_DATABASE_URL",
            "postgresql://postgres@127.0.0.1:5432/toptovar_test",
        ),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    dsn = _test_dsn()
    apply_migrations(dsn)
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    name VARCHAR(255),
                    contact VARCHAR(255),
                    location VARCHAR(255)
                )
                """
            )
            cur.execute(
                """
                ALTER TABLE users
                    ADD COLUMN IF NOT EXISTS contact VARCHAR(255),
                    ADD COLUMN IF NOT EXISTS location VARCHAR(255)
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS categories_product (
                    id BIGSERIAL PRIMARY KEY NOT NULL,
                    category_one VARCHAR(50),
                    category_two VARCHAR(50),
                    category_three VARCHAR(50) UNIQUE
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS product (
                    id BIGSERIAL PRIMARY KEY NOT NULL,
                    user_id BIGINT NOT NULL REFERENCES users(user_id),
                    category VARCHAR(100),
                    category_two VARCHAR(100),
                    category_three VARCHAR(100),
                    name VARCHAR(255),
                    available BOOLEAN DEFAULT TRUE
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS categories_search (
                    id BIGSERIAL PRIMARY KEY NOT NULL,
                    category TEXT NOT NULL,
                    datetime DATE NOT NULL,
                    user_id BIGINT NOT NULL REFERENCES users(user_id),
                    result TEXT,
                    link TEXT
                )
                """
            )
            cur.execute(
                """
                INSERT INTO users (user_id, name, contact, location)
                VALUES
                    (910001, 'Buyer One', '@buyer1', 'Moscow'),
                    (910002, 'Seller Tech', '+79990001122', 'Pavilion A1'),
                    (910003, 'Seller Food', '+79990003344', 'Pavilion B2')
                ON CONFLICT (user_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    contact = EXCLUDED.contact,
                    location = EXCLUDED.location
                """
            )
            cur.execute(
                """
                INSERT INTO categories_product (category_one, category_two, category_three)
                VALUES
                    ('Электроника', 'Смартфоны', 'Чехлы'),
                    ('Электроника', 'Ноутбуки', 'Чехлы для ноутбуков'),
                    ('Продукты', 'Напитки', 'Соки'),
                    ('Пустая', 'Без товаров', 'Ничего')
                ON CONFLICT (category_three) DO NOTHING
                """
            )
            cur.execute("DELETE FROM product WHERE user_id IN (910002, 910003)")
            cur.execute(
                """
                INSERT INTO product (user_id, category, category_two, category_three, name)
                VALUES
                    (910002, 'Электроника для CAT-02', 'Смартфоны', 'Чехлы', 'Синий чехол'),
                    (910003, 'Продукты', 'Напитки', 'Соки', 'Яблочный сок')
                """
            )
        conn.commit()


def test_cat_01_exact_before_partial_and_trim_case() -> None:
    """CAT-01: точное совпадение выше частичного, trim пробелов и регистронезависимость."""
    dsn = _test_dsn()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        res = search_categories(conn, query="  чехлы  ")
    titles = [item.category_three for item in res.items]
    assert len(titles) >= 2
    assert titles[0] == "Чехлы"
    assert "Чехлы для ноутбуков" in titles


def test_cat_02_sellers_by_category_tov_019_and_empty() -> None:
    """CAT-02: выдача продавцов с контактами и локациями, фикс TOV-019 (category_two), изоляция веток, пустая категория."""
    dsn = _test_dsn()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        # Уровень 2 (category_two = 'Смартфоны') при пустом/несовпадающем category_three (фикс TOV-019)
        res_lvl2 = find_sellers_by_category(
            conn,
            SellersByCategoryRequest(
                category_one="Электроника для CAT-02",
                category_two="  смартфоны ",
                category_three="Несуществующая",
                buyer_id=910001,
                save_history=True,
            ),
        )
        assert len(res_lvl2.sellers) == 1
        assert res_lvl2.sellers[0].user_id == 910002
        assert res_lvl2.sellers[0].contact == "+79990001122"
        assert res_lvl2.sellers[0].location == "Pavilion A1"
        assert res_lvl2.link is not None

        # Совместимость /contact/?link=...
        contacts = get_contacts_by_link(conn, link=res_lvl2.link)
        assert len(contacts.sellers) == 1
        assert contacts.sellers[0].user_id == 910002

        # Пустая категория без ошибки
        empty_res = find_sellers_by_category(
            conn,
            SellersByCategoryRequest(
                category_one="Пустая для проверки выдачи QA",
                category_two="Без товаров",
                category_three="Ничего",
            ),
        )
        assert empty_res.sellers == []


def test_catalog_path_filters_suggestions_and_expands_below_ten_products() -> None:
    with psycopg.connect(_test_dsn(), row_factory=dict_row) as conn:
        with conn.transaction(force_rollback=True):
            conn.execute(
                """INSERT INTO product (user_id, category, category_two, category_three, name, available)
                   SELECT 910002, 'Порог QA', 'Группа', 'Точная', 'Точный товар', TRUE
                   FROM generate_series(1, 9)"""
            )
            conn.execute(
                """INSERT INTO product (user_id, category, category_two, category_three, name, available)
                   VALUES (910003, 'Порог QA', 'Группа', 'Соседняя', 'Соседний товар', TRUE),
                          (910001, 'Порог QA', 'Другая группа', 'Другая', 'Товар раздела', TRUE),
                          (910003, 'Чужой раздел', 'Группа', 'Точная', 'Чужой товар', TRUE)"""
            )
            suggestions = search_categories(
                conn, query="чехлы", category_one="Электроника", category_two="Ноутбуки",
            )
            assert [item.category_three for item in suggestions.items] == ["Чехлы для ноутбуков"]
            payload = SellersByCategoryRequest(
                category_one="Порог QA", category_two="Группа", category_three="Точная",
            )

            def seller_ids(request=payload):
                result = find_sellers_by_category(conn, request)
                return [seller.user_id for seller in result.sellers]

            assert seller_ids() == [910002, 910003]
            sellers = find_sellers_by_category(conn, payload).sellers
            assert [[category.category_three for category in seller.matched_categories] for seller in sellers] == [
                ["Точная"], ["Соседняя"],
            ]
            conn.execute(
                """UPDATE product SET available = FALSE
                   WHERE id = (SELECT min(id) FROM product WHERE category = 'Порог QA' AND category_three = 'Точная')"""
            )
            assert seller_ids() == [910002, 910003, 910001]
            assert seller_ids(payload.model_copy(update={"category_two": "", "category_three": ""})) == [
                910001, 910002, 910003
            ]
            conn.execute("UPDATE product SET available = TRUE WHERE category = 'Порог QA'")
            conn.execute(
                """INSERT INTO product (user_id, category, category_two, category_three, name, available)
                   VALUES (910002, 'Порог QA', 'Группа', 'Точная', 'Десятый точный товар', TRUE)"""
            )
            assert seller_ids() == [910002]


def test_catalog_sqli_in_search() -> None:
    """SQLi в поиске категорий не ломает запрос и не возвращает лишнего."""
    dsn = _test_dsn()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        res = search_categories(conn, query="' OR '1'='1")
    assert res.items == []


def test_catalog_api_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    """HTTP-эндпоинты каталога и /contacts?link=... работают корректно."""
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-catalog-token")
    dsn = _test_dsn()
    app = FastAPI()
    app.state.db_pool = DatabasePool(dsn)
    app.include_router(catalog_router)

    headers = {"Authorization": "Bearer test-catalog-token"}

    with TestClient(app) as client:
        resp = client.get(
            "/internal/v1/catalog/categories/search",
            params={"q": "чехлы"},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"][0]["category_three"] == "Чехлы"


def test_catalog_requires_ready_buyer_and_scopes_search_history(monkeypatch: pytest.MonkeyPatch) -> None:
    bot_token = "test-catalog-bot-token"
    monkeypatch.setenv("BOT_TOKEN", bot_token)
    dsn = _test_dsn()
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, city, tfone, offerta, rights)
            VALUES (910011, NULL, '+12025550123', TRUE, 'user'),
                   (910012, 'Москва', '+12025550124', TRUE, 'user')
            ON CONFLICT (user_id) DO UPDATE SET city = EXCLUDED.city,
                tfone = EXCLUDED.tfone, offerta = EXCLUDED.offerta
            """
        )

    with TestClient(create_app(DatabasePool(dsn)), base_url="https://testserver") as client:
        categories_url = "/api/v1/catalog/categories/search"
        assert client.get(categories_url).status_code == 401

        def login(user_id: int) -> str:
            resp = client.post("/api/v1/auth/telegram-webapp", json={
                "init_data": build_init_data(user_id=user_id, bot_token=bot_token),
            })
            assert resp.status_code == 200
            return resp.cookies["tt_csrf"]

        headers = {"X-TT-CSRF": login(910011)}
        assert client.get(categories_url).status_code == 403
        assert client.patch("/api/v1/me/city", json={"city": "Казань"}, headers=headers).status_code == 200
        assert client.get(categories_url, params={"q": "чехлы"}).status_code == 200
        search = client.post("/api/v1/catalog/sellers/search", headers=headers, json={
            "category_three": "Чехлы", "save_history": True, "buyer_id": 910012,
        })
        assert search.status_code == 200
        link = search.json()["link"]
        assert link
        matching = client.get("/api/v1/catalog/contacts", params={"link": link}).json()
        assert matching["sellers"][0]["user_id"] == 910002

        login(910012)
        unrelated = client.get("/api/v1/catalog/contacts", params={"link": link}).json()
        assert unrelated["sellers"] == []
