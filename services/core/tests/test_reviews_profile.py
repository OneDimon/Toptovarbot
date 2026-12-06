import os
import uuid

from fastapi.testclient import TestClient
import psycopg
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    apply_migrations(_test_dsn())


def _seed_user(dsn: str, user_id: int, name: str) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city)
            VALUES (%s, %s, TRUE, '+79991112233', 'Москва')
            ON CONFLICT (user_id) DO UPDATE SET name = EXCLUDED.name, tfone = EXCLUDED.tfone
            """,
            (user_id, name),
        )
        conn.commit()


def _login(tc: TestClient, user_id: int) -> dict[str, str]:
    init_data = build_init_data(user_id=user_id, bot_token="test-bot-token-12345")
    resp = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200
    return {"X-TT-CSRF": resp.cookies.get("tt_csrf")}


def test_reviews_lifecycle_rating_filters_and_privacy(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", "test-bot-token-12345")
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-service-token-12345")
    dsn = _test_dsn()

    buyer_id = 998001
    loader_id = 998002
    stranger_id = 998003
    _seed_user(dsn, buyer_id, "Покупатель 1")
    _seed_user(dsn, loader_id, "Грузчик 1")
    _seed_user(dsn, stranger_id, "Посторонний")

    with psycopg.connect(dsn) as conn:
        conn.execute("DELETE FROM user_reviews WHERE author_id IN (%s, %s, %s) OR target_id IN (%s, %s)",
                     (buyer_id, loader_id, stranger_id, buyer_id, loader_id))
        conn.execute("DELETE FROM user_rating_cache WHERE user_id IN (%s, %s)", (buyer_id, loader_id))
        order_new = conn.execute(
            """
            INSERT INTO delivery_order (buyer_id, loader_id, description, address_from, address_to, status)
            VALUES (%s, %s, 'Незавершённая', 'А', 'Б', 'in_progress') RETURNING id
            """,
            (buyer_id, loader_id),
        ).fetchone()[0]
        order_done = conn.execute(
            """
            INSERT INTO delivery_order (buyer_id, loader_id, description, address_from, address_to, status)
            VALUES (%s, %s, 'Завершённая', 'А', 'Б', 'done') RETURNING id
            """,
            (buyer_id, loader_id),
        ).fetchone()[0]
        conn.commit()

    pool = DatabasePool(dsn)
    app = create_app(pool)
    with TestClient(app, base_url="https://testserver") as tc:
        h_buyer = _login(tc, buyer_id)
        # Незавершённая отгрузка -> 409
        r_not_done = tc.post(
            "/api/v1/reviews",
            headers={**h_buyer, "Idempotency-Key": f"nd-{uuid.uuid4().hex}"},
            json={"interaction_type": "delivery_done", "interaction_ref": order_new, "rating": 5},
        )
        assert r_not_done.status_code == 409

        # Чужой пользователь -> 403
        h_stranger = _login(tc, stranger_id)
        r_stranger = tc.post(
            "/api/v1/reviews",
            headers={**h_stranger, "Idempotency-Key": f"st-{uuid.uuid4().hex}"},
            json={"interaction_type": "delivery_done", "interaction_ref": order_done, "rating": 1},
        )
        assert r_stranger.status_code == 403

        # Покупатель оценивает грузчика на 5 с текстом
        h_buyer = _login(tc, buyer_id)
        key = f"ok-{uuid.uuid4().hex}"
        r_ok = tc.post(
            "/api/v1/reviews",
            headers={**h_buyer, "Idempotency-Key": key},
            json={
                "interaction_type": "delivery_done",
                "interaction_ref": order_done,
                "rating": 5,
                "review_text": "Быстро и аккуратно",
            },
        )
        assert r_ok.status_code == 201
        assert r_ok.json()["idempotent_replay"] is False

        # Повтор с тем же ключом -> idempotent_replay=True
        r_replay = tc.post(
            "/api/v1/reviews",
            headers={**h_buyer, "Idempotency-Key": key},
            json={
                "interaction_type": "delivery_done",
                "interaction_ref": order_done,
                "rating": 5,
                "review_text": "Быстро и аккуратно",
            },
        )
        assert r_replay.status_code == 201
        assert r_replay.json()["idempotent_replay"] is True

        # Повтор с другим ключом -> 409 review_already_exists
        r_dup = tc.post(
            "/api/v1/reviews",
            headers={**h_buyer, "Idempotency-Key": f"dup-{uuid.uuid4().hex}"},
            json={"interaction_type": "delivery_done", "interaction_ref": order_done, "rating": 1},
        )
        assert r_dup.status_code == 409

        # Грузчик оценивает покупателя на 1 без текста
        h_loader = _login(tc, loader_id)
        r_l = tc.post(
            "/api/v1/reviews",
            headers={**h_loader, "Idempotency-Key": f"ld-{uuid.uuid4().hex}"},
            json={"interaction_type": "loader_rates_buyer", "interaction_ref": order_done, "rating": 1},
        )
        assert r_l.status_code == 201

        # Публичный профиль грузчика: рейтинг 5.0, без tfone
        prof = tc.get(f"/api/v1/users/{loader_id}/profile")
        assert prof.status_code == 200
        pdata = prof.json()
        assert "tfone" not in pdata
        assert pdata["rating"]["avg_rating"] == 5.0
        assert pdata["rating"]["as_loader_avg"] == 5.0

        # Фильтры отзывов
        revs_loader = tc.get(f"/api/v1/users/{loader_id}/reviews?role=loader&page=1&limit=10")
        assert revs_loader.status_code == 200
        assert revs_loader.json()["total"] == 1
        revs_seller = tc.get(f"/api/v1/users/{loader_id}/reviews?role=seller&page=1&limit=10")
        assert revs_seller.status_code == 200
        assert revs_seller.json()["total"] == 0
