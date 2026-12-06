from concurrent.futures import ThreadPoolExecutor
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


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    os.environ.setdefault("BOT_TOKEN", "test-bot-token")
    apply_migrations(_test_dsn())


def _seed_user(dsn: str, user_id: int, *, balance: float = 0, rights: str = "user") -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights)
            VALUES (%s, %s, TRUE, '+79990001122', 'Москва', %s)
            ON CONFLICT (user_id) DO UPDATE SET rights = EXCLUDED.rights
            """,
            (user_id, f"WdUser {user_id}", rights),
        )
        conn.execute("DELETE FROM withdrawal_requests WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM coin_transactions WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM coins_wallet WHERE user_id = %s", (user_id,))
        conn.execute(
            "INSERT INTO coins_wallet (user_id, coins_balance) VALUES (%s, %s)",
            (user_id, balance),
        )
        conn.commit()


def _login(client: TestClient, user_id: int) -> dict[str, str]:
    bot_token = os.getenv("BOT_TOKEN", "test-bot-token")
    init_data = build_init_data(user_id=user_id, bot_token=bot_token)
    resp = client.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200, resp.text
    csrf = client.cookies.get("tt_csrf", "")
    return {"X-TT-CSRF": csrf, "Origin": "https://testserver"}


def test_withdrawal_validation_and_prod_disabled(monkeypatch) -> None:
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid = 990000884001
    _seed_user(dsn, uid, balance=30)

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, uid)

        # Below min 10
        r_min = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 5, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_min.status_code == 400

        # Above balance 30
        r_bal = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 100, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_bal.status_code == 409

        # Invalid card
        r_card = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 10, "wallet_type": "bank_card", "wallet_address": "1234"},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_card.status_code == 400

        # Invalid TRC20 prefix
        r_trc = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 10, "wallet_type": "usdt_trc20", "wallet_address": "0x1234567890"},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_trc.status_code == 400

        assert client.get("/api/v1/wallet").json()["coins_balance"] == 30.0

        monkeypatch.setenv("CORE_PAYMENT_MODE", "prod")
        r_prod = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 10, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_prod.status_code == 403


def test_withdrawal_concurrent_and_idempotent_replay(monkeypatch) -> None:
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid = 990000884002
    _seed_user(dsn, uid, balance=30)

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, uid)
        k1 = uuid.uuid4().hex
        k2 = uuid.uuid4().hex

        def _submit(key: str):
            return client.post(
                "/api/v1/wallet/withdrawals",
                json={"coins_amount": 20, "wallet_type": "usdt_trc20", "wallet_address": "T9876543210"},
                headers={**headers, "Idempotency-Key": key},
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            r1, r2 = [f.result() for f in (pool.submit(_submit, k1), pool.submit(_submit, k2))]

        statuses = sorted([r1.status_code, r2.status_code])
        assert statuses == [200, 409]
        winner = r1 if r1.status_code == 200 else r2
        winner_key = k1 if r1.status_code == 200 else k2
        assert winner.json()["coins_balance"] == 10.0

        # Replay winning key
        replay = _submit(winner_key)
        assert replay.status_code == 200
        assert replay.json()["idempotent_replay"] is True
        assert client.get("/api/v1/wallet").json()["coins_balance"] == 10.0

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM withdrawal_requests WHERE user_id = %s",
            (uid,),
        ).fetchone()["cnt"]
        assert cnt == 1
        outbox = conn.execute(
            "SELECT COUNT(*) AS cnt FROM core_outbox WHERE event_type = 'withdrawal.requested' AND aggregate_id = %s",
            (str(winner.json()["id"]),),
        ).fetchone()["cnt"]
        assert outbox == 1


def test_withdrawal_admin_approve_and_reject_refund(monkeypatch) -> None:
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid = 990000884003
    admin_id = 990000884004
    _seed_user(dsn, uid, balance=50, rights="user")
    _seed_user(dsn, admin_id, balance=0, rights="admin")

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        h_user = _login(client, uid)
        w1 = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 20, "wallet_type": "bank_card", "wallet_address": "4276 1234 5678 9012"},
            headers={**h_user, "Idempotency-Key": uuid.uuid4().hex},
        ).json()
        w2 = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 10, "wallet_type": "usdt_erc20", "wallet_address": "0x1234567890abcdef"},
            headers={**h_user, "Idempotency-Key": uuid.uuid4().hex},
        ).json()

        # Non-admin forbidden
        r_forb = client.post(
            f"/api/v1/wallet/withdrawals/{w1['id']}/resolve",
            json={"decision": "approve"},
            headers=h_user,
        )
        assert r_forb.status_code == 403

        # Admin rejects w1 -> refund 20 (balance 20 -> 40)
        h_admin = _login(client, admin_id)
        r_rej = client.post(
            f"/api/v1/wallet/withdrawals/{w1['id']}/resolve",
            json={"decision": "reject", "comment": "Тестовый возврат"},
            headers=h_admin,
        )
        assert r_rej.status_code == 200
        assert r_rej.json()["status"] == "rejected"

        # Admin approves w2
        r_app = client.post(
            f"/api/v1/wallet/withdrawals/{w2['id']}/resolve",
            json={"decision": "approve", "comment": "Одобрено"},
            headers=h_admin,
        )
        assert r_app.status_code == 200
        assert r_app.json()["status"] == "completed"

        _login(client, uid)
        assert client.get("/api/v1/wallet").json()["coins_balance"] == 40.0
