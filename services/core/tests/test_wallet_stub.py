from concurrent.futures import ThreadPoolExecutor
import os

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
    os.environ.setdefault("BOT_TOKEN", "test-bot-token")
    apply_migrations(_test_dsn())


def _seed_wallet_user(dsn: str, user_id: int) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights)
            VALUES (%s, %s, TRUE, '+79990001122', 'Москва', 'user')
            ON CONFLICT (user_id) DO UPDATE SET name = EXCLUDED.name
            """,
            (user_id, f"WalletUser {user_id}"),
        )
        conn.execute("DELETE FROM coin_transactions WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM coins_wallet WHERE user_id = %s", (user_id,))
        conn.commit()


def _login(client: TestClient, user_id: int) -> dict[str, str]:
    bot_token = os.getenv("BOT_TOKEN", "test-bot-token")
    init_data = build_init_data(user_id=user_id, bot_token=bot_token)
    resp = client.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200, resp.text
    csrf = client.cookies.get("tt_csrf", "")
    return {"X-TT-CSRF": csrf, "Origin": "https://testserver"}


def test_wallet_summary_and_help(monkeypatch) -> None:
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid = 990000882001
    _seed_wallet_user(dsn, uid)

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, uid)
        resp = client.get("/api/v1/wallet")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["user_id"] == uid
        assert data["coins_balance"] == 0.0
        assert data["rub_equivalent"] == 0.0
        assert data["coin_rate_rub"] > 0
        assert data["stub_enabled"] is True
        assert "коин" in data["help_text"].lower()


def test_wallet_stub_topup_all_statuses_and_refund(monkeypatch) -> None:
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid = 990000882002
    _seed_wallet_user(dsn, uid)

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, uid)

        # 1) Create pending 40 -> balance still 0, then fail -> balance 0
        p1 = client.post("/api/v1/wallet/topup/stub", json={"amount": 40}, headers=headers)
        assert p1.status_code == 200, p1.text
        pid1 = p1.json()["payment_id"]
        assert p1.json()["status"] == "pending"
        assert p1.json()["coins_balance"] == 0.0

        f1 = client.post(
            f"/api/v1/wallet/topup/stub/{pid1}/simulate",
            json={"status": "failed"},
            headers=headers,
        )
        assert f1.status_code == 200, f1.text
        assert f1.json()["status"] == "failed"
        assert f1.json()["coins_balance"] == 0.0

        # 2) Create pending 40, then cancel -> balance 0
        p2 = client.post("/api/v1/wallet/topup/stub", json={"amount": 40}, headers=headers)
        assert p2.status_code == 200, p2.text
        pid2 = p2.json()["payment_id"]
        c2 = client.post(
            f"/api/v1/wallet/topup/stub/{pid2}/simulate",
            json={"status": "cancelled"},
            headers=headers,
        )
        assert c2.status_code == 200, c2.text
        assert c2.json()["status"] == "cancelled"
        assert c2.json()["coins_balance"] == 0.0

        # 3) Create pending 40, then complete -> balance 40
        p3 = client.post("/api/v1/wallet/topup/stub", json={"amount": 40}, headers=headers)
        assert p3.status_code == 200, p3.text
        pid3 = p3.json()["payment_id"]
        ok3 = client.post(
            f"/api/v1/wallet/topup/stub/{pid3}/simulate",
            json={"status": "completed"},
            headers=headers,
        )
        assert ok3.status_code == 200, ok3.text
        assert ok3.json()["status"] == "completed"
        assert ok3.json()["coins_balance"] == 40.0
        assert ok3.json()["idempotent_replay"] is False

        # 4) Sequential replay -> still 40, idempotent_replay=True
        replay_seq = client.post(
            f"/api/v1/wallet/topup/stub/{pid3}/simulate",
            json={"status": "completed"},
            headers=headers,
        )
        assert replay_seq.status_code == 200, replay_seq.text
        assert replay_seq.json()["coins_balance"] == 40.0
        assert replay_seq.json()["idempotent_replay"] is True

        # 5) Concurrent replay on new pending payment
        p4 = client.post("/api/v1/wallet/topup/stub", json={"amount": 10}, headers=headers)
        pid4 = p4.json()["payment_id"]

        def _complete():
            return client.post(
                f"/api/v1/wallet/topup/stub/{pid4}/simulate",
                json={"status": "completed"},
                headers=headers,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            r1, r2 = [f.result() for f in (pool.submit(_complete), pool.submit(_complete))]
        assert r1.status_code == 200 and r2.status_code == 200
        assert {r1.json()["idempotent_replay"], r2.json()["idempotent_replay"]} == {False, True}
        assert client.get("/api/v1/wallet").json()["coins_balance"] == 50.0

        # 6) Refund pid3 (40) -> balance 10, refund tx in history
        ref3 = client.post(
            f"/api/v1/wallet/topup/stub/{pid3}/simulate",
            json={"status": "refunded"},
            headers=headers,
        )
        assert ref3.status_code == 200, ref3.text
        assert ref3.json()["status"] == "refunded"
        assert ref3.json()["coins_balance"] == 10.0

        tx_resp = client.get("/api/v1/wallet/transactions?limit=20")
        assert tx_resp.status_code == 200
        types = [item["type"] for item in tx_resp.json()["items"]]
        assert "refund_stub" in types


def test_wallet_stub_disabled_in_prod_mode(monkeypatch) -> None:
    monkeypatch.setenv("CORE_PAYMENT_MODE", "prod")
    dsn = _test_dsn()
    uid = 990000882003
    _seed_wallet_user(dsn, uid)

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, uid)
        w = client.get("/api/v1/wallet")
        assert w.status_code == 200
        assert w.json()["stub_enabled"] is False

        p = client.post("/api/v1/wallet/topup/stub", json={"amount": 40}, headers=headers)
        assert p.status_code == 403


def test_wallet_foreign_payment_forbidden(monkeypatch) -> None:
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid_a = 990000882004
    uid_b = 990000882005
    _seed_wallet_user(dsn, uid_a)
    _seed_wallet_user(dsn, uid_b)

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client_a:
        headers_a = _login(client_a, uid_a)
        p = client_a.post("/api/v1/wallet/topup/stub", json={"amount": 40}, headers=headers_a)
        pid = p.json()["payment_id"]

    with TestClient(app, base_url="https://testserver") as client_b:
        headers_b = _login(client_b, uid_b)
        resp = client_b.post(
            f"/api/v1/wallet/topup/stub/{pid}/simulate",
            json={"status": "completed"},
            headers=headers_b,
        )
        assert resp.status_code == 403
