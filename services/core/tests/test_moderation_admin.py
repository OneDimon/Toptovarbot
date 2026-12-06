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


def _seed(dsn: str, user_id: int, name: str, *, rights: str = "user", loader_ready: bool = False) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights)
            VALUES (%s, %s, TRUE, '+79990001122', 'Москва', %s)
            ON CONFLICT (user_id) DO UPDATE SET name = EXCLUDED.name, rights = EXCLUDED.rights
            """,
            (user_id, name, rights),
        )
        if loader_ready:
            conn.execute(
                """
                WITH ins AS (
                    INSERT INTO location_loader (user_id, name_of_place, sector, floar)
                    VALUES (%s, 'р-к Садовод', 'А', '1')
                    ON CONFLICT (user_id) DO UPDATE SET name_of_place = EXCLUDED.name_of_place
                    RETURNING id
                )
                INSERT INTO location_loader_lines (location_loader_id, line)
                SELECT id, '1' FROM ins ON CONFLICT DO NOTHING
                """,
                (user_id,),
            )
        conn.commit()


def _login(tc: TestClient, user_id: int) -> dict[str, str]:
    init_data = build_init_data(user_id=user_id, bot_token="test-bot-token-12345")
    resp = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200
    return {"X-TT-CSRF": resp.cookies.get("tt_csrf")}


def test_moderation_and_admin_rights(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", "test-bot-token-12345")
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-service-token-12345")
    dsn = _test_dsn()

    admin_id = 999001
    loader_id = 999002
    seller_id = 999003
    ordinary_id = 999004
    _seed(dsn, admin_id, "Admin User", rights="admin")
    _seed(dsn, loader_id, "Loader User", loader_ready=True)
    _seed(dsn, seller_id, "Seller Target")
    _seed(dsn, ordinary_id, "Ordinary User")

    pool = DatabasePool(dsn)
    app = create_app(pool)
    with TestClient(app, base_url="https://testserver") as tc:
        h_loader = _login(tc, loader_id)
        found = tc.get("/api/v1/moderation/sellers/search?q=Seller")
        assert found.status_code == 200
        assert any(item["seller_id"] == seller_id for item in found.json())

        c_resp = tc.post(
            "/api/v1/moderation/location-checks",
            headers={**h_loader, "Idempotency-Key": f"chk-{uuid.uuid4().hex}"},
            json={"seller_id": seller_id, "text_address": "Садовод, ряд 4", "photo": "/api/v1/moderation/photos/1"},
        )
        assert c_resp.status_code == 201
        check_id = c_resp.json()["check"]["id"]

        # Обычный пользователь -> 403
        h_ord = _login(tc, ordinary_id)
        assert tc.get("/api/v1/admin/location-checks").status_code == 403
        assert tc.post(
            f"/api/v1/admin/location-checks/{check_id}/decision",
            headers={**h_ord, "Idempotency-Key": f"d-{uuid.uuid4().hex}"},
            json={"approved": True},
        ).status_code == 403
        assert tc.post(
            "/api/v1/admin/rights/grant",
            headers=h_ord,
            json={"target_user_id": ordinary_id},
        ).status_code == 403

        # Админ принимает решение и выдаёт права
        h_admin = _login(tc, admin_id)
        q = tc.get("/api/v1/admin/location-checks?status=pending")
        assert q.status_code == 200
        assert any(item["id"] == check_id for item in q.json())

        dec = tc.post(
            f"/api/v1/admin/location-checks/{check_id}/decision",
            headers={**h_admin, "Idempotency-Key": f"dec-{uuid.uuid4().hex}"},
            json={"approved": True, "comment_admin": "Ок"},
        )
        assert dec.status_code == 200
        assert dec.json()["check"]["confirmed"] is True

        # Повтор с другим ключом -> 409 already_moderated
        dec2 = tc.post(
            f"/api/v1/admin/location-checks/{check_id}/decision",
            headers={**h_admin, "Idempotency-Key": f"dec2-{uuid.uuid4().hex}"},
            json={"approved": False},
        )
        assert dec2.status_code == 409

        # Неизвестный ID -> 404
        assert tc.post(
            "/api/v1/admin/rights/grant",
            headers=h_admin,
            json={"target_user_id": 999999999},
        ).status_code == 404

        # Выдача прав ordinary_id -> успех, затем already_admin=True
        g1 = tc.post("/api/v1/admin/rights/grant", headers=h_admin, json={"target_user_id": ordinary_id})
        assert g1.status_code == 200 and g1.json()["already_admin"] is False
        g2 = tc.post("/api/v1/admin/rights/grant", headers=h_admin, json={"target_user_id": ordinary_id})
        assert g2.status_code == 200 and g2.json()["already_admin"] is True

        # Новый админ может открыть очередь
        _login(tc, ordinary_id)
        assert tc.get("/api/v1/admin/location-checks").status_code == 200
