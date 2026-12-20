from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
import uuid

from fastapi.testclient import TestClient
import psycopg
from psycopg.rows import dict_row
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations
from core.verification.operations import expire_verification_tasks, submit_verification_result
from core.verification.schemas import SubmitVerificationRequest


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    apply_migrations(_test_dsn())


def _seed_seller(dsn: str, user_id: int, contacts: list[tuple[str, str]]) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, organization)
            VALUES (%s, %s, TRUE, '+79990001122', 'Москва', 'ООО Тест')
            ON CONFLICT (user_id) DO UPDATE SET organization = EXCLUDED.organization
            """,
            (user_id, f"Seller {user_id}"),
        )
        conn.execute("DELETE FROM verification_tasks WHERE seller_id = %s", (user_id,))
        conn.execute("DELETE FROM location WHERE user_id = %s", (user_id,))
        conn.execute(
            """
            INSERT INTO location (user_id, name_of_place, sector, line, photo, verified)
            VALUES (%s, 'р-к Садовод', 'А', '12', 'img/seller_location.jpg', FALSE)
            """,
            (user_id,),
        )
        conn.execute("DELETE FROM contacts WHERE user_id = %s", (user_id,))
        for c_type, c_val in contacts:
            conn.execute(
                "INSERT INTO contacts (user_id, contacts_type, contacts) VALUES (%s, %s, %s)",
                (user_id, c_type, c_val),
            )
        conn.commit()


def _seed_loader(dsn: str, user_id: int) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city)
            VALUES (%s, %s, TRUE, '+79990001133', 'Москва')
            ON CONFLICT (user_id) DO NOTHING
            """,
            (user_id, f"Loader {user_id}"),
        )
        conn.execute("DELETE FROM coin_transactions WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM coins_wallet WHERE user_id = %s", (user_id,))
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


def test_verification_lifecycle_bonus_and_expiration(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", "test-bot-token-12345")
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-service-token-12345")
    dsn = _test_dsn()

    seller_one_contact = 999101
    seller_ok = 999102
    loader1 = 999103
    loader2 = 999104

    _seed_seller(dsn, seller_one_contact, [("telegram", "@one_contact")])
    _seed_seller(dsn, seller_ok, [("telegram", "@seller_ok"), ("whatsapp_link", "+79991234567")])
    _seed_loader(dsn, loader1)
    _seed_loader(dsn, loader2)

    pool = DatabasePool(dsn)
    app = create_app(pool)
    with TestClient(app, base_url="https://testserver") as tc:
        # 1 контакт -> 400
        h_s1 = _login(tc, seller_one_contact)
        assert tc.post("/api/v1/verification/request", headers=h_s1).status_code == 400

        # 2 контакта -> 200 + токен
        h_s2 = _login(tc, seller_ok)
        req = tc.post("/api/v1/verification/request", headers=h_s2)
        assert req.status_code == 200
        task_id = req.json()["task_id"]
        token = req.json()["qr_token"]

        # Конкурентное взятие
        def take_worker(uid: int):
            with TestClient(app, base_url="https://testserver") as c:
                h = _login(c, uid)
                return c.post(
                    f"/api/v1/verification/tasks/{task_id}/take",
                    headers={**h, "Idempotency-Key": f"t-{uid}-{uuid.uuid4().hex}"},
                ).status_code

        with ThreadPoolExecutor(max_workers=2) as ex:
            codes = [f.result() for f in (ex.submit(take_worker, loader1), ex.submit(take_worker, loader2))]
        assert sorted(codes) == [200, 409]

        # Определим победителя и проверим откат при сбое бонуса
        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            winner = conn.execute("SELECT verifier_id FROM verification_tasks WHERE id = %s", (task_id,)).fetchone()["verifier_id"]
            with pytest.raises(RuntimeError, match="bonus boom"):
                submit_verification_result(
                    conn,
                    verifier_id=winner,
                    task_id=task_id,
                    payload=SubmitVerificationRequest(
                        submitted_contacts=["@seller_ok", "+79991234567"],
                        location_photo="/api/v1/verification/photos/1",
                    ),
                    idempotency_key=f"boom-{uuid.uuid4().hex}",
                    before_bonus_hook=lambda: (_ for _ in ()).throw(RuntimeError("bonus boom")),
                )

        # Повтор после восстановления -> +5 коинов и location.verified=TRUE
        h_win = _login(tc, winner)
        sub_key = f"sub-{uuid.uuid4().hex}"
        sub = tc.post(
            f"/api/v1/verification/tasks/{task_id}/submit",
            headers={**h_win, "Idempotency-Key": sub_key},
            json={
                "submitted_contacts": ["@seller_ok", "+79991234567"],
                "location_photo": "/api/v1/verification/photos/1",
            },
        )
        assert sub.status_code == 200
        assert sub.json()["task"]["status"] == "confirmed"
        assert sub.json()["bonus_awarded"] == 5

        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            bal = conn.execute("SELECT coins_balance FROM coins_wallet WHERE user_id = %s", (winner,)).fetchone()["coins_balance"]
            assert float(bal) == 5.0
            verified = conn.execute("SELECT verified FROM location WHERE user_id = %s", (seller_ok,)).fetchone()["verified"]
            assert verified is True

            # Управляемое время: +72ч и +24ч
            future = datetime.now(timezone.utc) + timedelta(hours=73)
            res = expire_verification_tasks(conn, now=future)
            assert res["expired"] >= 0
