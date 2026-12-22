import os

from fastapi.testclient import TestClient
import psycopg
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations
from core.publication.repository import DEFAULT_FEED_MARKETS


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    os.environ.setdefault("BOT_TOKEN", "test-bot-token")
    apply_migrations(_test_dsn())


def _login(client: TestClient, user_id: int) -> str:
    bot_token = os.getenv("BOT_TOKEN", "test-bot-token")
    init_data = build_init_data(user_id=user_id, bot_token=bot_token)
    resp = client.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200, resp.text
    return client.cookies.get("tt_csrf", "")


def _seed_seller(conn: psycopg.Connection, user_id: int, org: str, market: str) -> None:
    conn.execute(
        """
        INSERT INTO users (user_id, name, organization, offerta, tfone, city, rights, subscription, date_end_subscription)
        VALUES (%s, 'Тест Продавец', %s, TRUE, '+79990001122', 'Москва', 'user', TRUE, NOW() + INTERVAL '30 days')
        ON CONFLICT (user_id) DO UPDATE
            SET organization = EXCLUDED.organization,
                subscription = TRUE,
                date_end_subscription = NOW() + INTERVAL '30 days'
        """,
        (user_id, org),
    )
    conn.execute("DELETE FROM location WHERE user_id = %s", (user_id,))
    conn.execute(
        """
        INSERT INTO location (user_id, name_of_place, sector, line, place, address, photo, verified)
        VALUES (%s, %s, 'А', '5', '12', 'ул. Складская 1', 'img/test_loc.jpg', TRUE)
        """,
        (user_id, market),
    )
    conn.execute("DELETE FROM contacts WHERE user_id = %s", (user_id,))
    conn.execute(
        "INSERT INTO contacts (user_id, contacts_type, contacts) VALUES (%s, 'telegram', '@test_seller')",
        (user_id,),
    )


def _cleanup(conn: psycopg.Connection, user_ids: list[int]) -> None:
    conn.execute(
        "DELETE FROM core_outbox WHERE aggregate_type = 'product' AND aggregate_id IN (SELECT id::text FROM product WHERE user_id = ANY(%s))",
        (user_ids,),
    )
    conn.execute("DELETE FROM product WHERE user_id = ANY(%s)", (user_ids,))
    conn.execute("DELETE FROM user_rating_cache WHERE user_id = ANY(%s)", (user_ids,))
    conn.execute("DELETE FROM location WHERE user_id = ANY(%s)", (user_ids,))
    conn.execute("DELETE FROM location_loader WHERE user_id = ANY(%s)", (user_ids,))
    conn.execute("DELETE FROM contacts WHERE user_id = ANY(%s)", (user_ids,))
    conn.execute("DELETE FROM users WHERE user_id = ANY(%s)", (user_ids,))


def test_feed_markets_union_and_product_quantity_with_rating() -> None:
    """POS + BND + NEU + DATA: all default + custom + loader markets appear; quantity, date, and rating flow through."""
    dsn = _test_dsn()
    seller_id = 990000992001
    loader_id = 990000992002
    custom_warehouse = "Склад Восток-992"
    loader_market = "База Грузчик-992"
    all_ids = [seller_id, loader_id]

    with psycopg.connect(dsn) as conn:
        _cleanup(conn, all_ids)
        _seed_seller(conn, seller_id, "ИП Опт Тест", custom_warehouse)
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights)
            VALUES (%s, 'Грузчик Тест', TRUE, '+79990001123', 'Москва', 'user')
            """,
            (loader_id,),
        )
        conn.execute(
            """
            INSERT INTO location_loader (user_id, name_of_place, address)
            VALUES (%s, %s, 'ул. Складская 1')
            """,
            (loader_id, loader_market),
        )
        conn.execute(
            """
            INSERT INTO user_rating_cache (user_id, avg_rating, total_reviews)
            VALUES (%s, 4.75, 12)
            ON CONFLICT (user_id) DO UPDATE SET avg_rating = 4.75, total_reviews = 12
            """,
            (seller_id,),
        )
        conn.commit()

    try:
        app = create_app(DatabasePool(dsn))
        with TestClient(app, base_url="https://testserver") as client:
            csrf = _login(client, seller_id)
            headers = {"X-TT-CSRF": csrf, "Origin": "https://testserver"}

            # POS: publish product with quantity=150
            pub_resp = client.post(
                "/api/v1/products/publish",
                headers={**headers, "Idempotency-Key": "tov037-qty-150"},
                json={
                    "name": "Куртка Опт 150",
                    "description": "Живое фото с точки",
                    "category": "Одежда",
                    "category_two": "Верхняя",
                    "category_three": "Куртки",
                    "price": 1200,
                    "quantity": 150,
                    "photo": "img/sample_tov037.jpg",
                },
            )
            assert pub_resp.status_code == 200, pub_resp.text
            prod_data = pub_resp.json()["product"]
            assert prod_data["quantity"] == 150
            prod_id = prod_data["id"]

            # Verify outbox payload carries quantity and date_publication
            with psycopg.connect(dsn) as conn:
                outbox_row = conn.execute(
                    "SELECT payload FROM core_outbox WHERE id = %s",
                    (pub_resp.json()["outbox_event_id"],),
                ).fetchone()
                assert outbox_row is not None
                outbox_payload = outbox_row[0]
                assert outbox_payload["quantity"] == 150
                assert outbox_payload["date_publication"] == prod_data["date_publication"]

            # BND: quantity=0 is allowed
            zero_resp = client.post(
                "/api/v1/products/publish",
                headers={**headers, "Idempotency-Key": "tov037-qty-0"},
                json={
                    "name": "Партия Ноль",
                    "description": "Проверка границы 0",
                    "category": "Одежда",
                    "category_two": "Верхняя",
                    "category_three": "Куртки",
                    "price": 900,
                    "quantity": 0,
                    "photo": "img/sample_tov037.jpg",
                },
            )
            assert zero_resp.status_code == 200, zero_resp.text
            assert zero_resp.json()["product"]["quantity"] == 0

            # POS: publish without quantity -> None
            none_resp = client.post(
                "/api/v1/products/publish",
                headers={**headers, "Idempotency-Key": "tov037-qty-none"},
                json={
                    "name": "Без количества",
                    "description": "По запросу",
                    "category": "Одежда",
                    "category_two": "Верхняя",
                    "category_three": "Куртки",
                    "price": 800,
                    "photo": "img/sample_tov037.jpg",
                },
            )
            assert none_resp.status_code == 200, none_resp.text
            assert none_resp.json()["product"]["quantity"] is None

            # NEG / BND: negative quantity -> 422
            bad_resp = client.post(
                "/api/v1/products/publish",
                headers={**headers, "Idempotency-Key": "tov037-qty-neg"},
                json={
                    "name": "Невалидный остаток",
                    "description": "Минус один",
                    "category": "Одежда",
                    "category_two": "Верхняя",
                    "category_three": "Куртки",
                    "price": 800,
                    "quantity": -1,
                    "photo": "img/sample_tov037.jpg",
                },
            )
            assert bad_resp.status_code == 422

            # POS: feed returns default markets + custom warehouse + loader market
            feed_resp = client.get("/api/v1/products/feed", params={"limit": 50})
            assert feed_resp.status_code == 200, feed_resp.text
            feed = feed_resp.json()
            markets = feed["markets"]
            for expected in DEFAULT_FEED_MARKETS:
                assert expected in markets, f"Missing default market {expected}"
            assert custom_warehouse in markets
            assert loader_market in markets
            assert len(markets) == len({m.casefold() for m in markets})

            by_id = {item["id"]: item for item in feed["items"]}
            assert by_id[prod_id]["quantity"] == 150
            assert by_id[prod_id]["seller_rating_avg"] == 4.75
            assert by_id[prod_id]["seller_rating_count"] == 12
            assert by_id[prod_id]["date_publication"] is not None
            assert by_id[none_resp.json()["product"]["id"]]["quantity"] is None

            # NEU: repeated call returns stable market list
            feed_resp_2 = client.get("/api/v1/products/feed", params={"limit": 50})
            assert feed_resp_2.status_code == 200
            assert feed_resp_2.json()["markets"] == markets

            # DATA / SQL: SQLi string in market filter is safe
            sqli_resp = client.get(
                "/api/v1/products/feed",
                params={"market": "'; DROP TABLE product; --"},
            )
            assert sqli_resp.status_code == 200
            assert sqli_resp.json()["items"] == []
    finally:
        with psycopg.connect(dsn) as conn:
            _cleanup(conn, all_ids)
            conn.commit()
