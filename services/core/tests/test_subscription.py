from datetime import datetime, timedelta, timezone
import os
import uuid

from fastapi.testclient import TestClient
import psycopg
from psycopg.rows import dict_row
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.delivery.operations import _require_active_subscription
from core.devtools.sign_init_data import build_init_data
from core.errors import CoreError
from core.migrate import apply_migrations
from core.subscription.operations import get_subscription_status


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    os.environ.setdefault("BOT_TOKEN", "test-bot-token")
    apply_migrations(_test_dsn())


def _seed_user(
    dsn: str,
    user_id: int,
    *,
    balance: float = 0,
    rank: str = "ASSISTANT",
    sponsor_id: int | None = None,
) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights, subscription, date_end_subscription)
            VALUES (%s, %s, TRUE, '+79990001122', 'Москва', 'user', FALSE, NULL)
            ON CONFLICT (user_id) DO UPDATE SET
                subscription = FALSE,
                date_end_subscription = NULL
            """,
            (user_id, f"SubUser {user_id}"),
        )
        conn.execute("DELETE FROM coin_transactions WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM coins_wallet WHERE user_id = %s", (user_id,))
        conn.execute(
            "INSERT INTO coins_wallet (user_id, coins_balance) VALUES (%s, %s)",
            (user_id, balance),
        )
        conn.execute(
            """
            INSERT INTO rank_config (rank_name, min_nso, subscription_cost, sort_order)
            VALUES
                ('ASSISTANT', 0, 20, 1),
                ('STAR_1', 100, 20, 2),
                ('STAR_2', 300, 40, 3)
            ON CONFLICT (rank_name) DO UPDATE SET subscription_cost = EXCLUDED.subscription_cost
            """
        )
        conn.execute("DELETE FROM referral WHERE user_id = %s", (user_id,))
        conn.execute(
            """
            INSERT INTO referral (user_id, link, referrer_id, status, potential_status, points, group_points, sop, balance)
            VALUES (%s, %s, %s, %s, %s, 0, 0, 0, 0)
            """,
            (user_id, str(user_id), sponsor_id or user_id, rank, rank),
        )
        conn.commit()


def _login(client: TestClient, user_id: int) -> dict[str, str]:
    bot_token = os.getenv("BOT_TOKEN", "test-bot-token")
    init_data = build_init_data(user_id=user_id, bot_token=bot_token)
    resp = client.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200, resp.text
    csrf = client.cookies.get("tt_csrf", "")
    return {"X-TT-CSRF": csrf, "Origin": "https://testserver"}


def test_buy_day_and_month_subscription_and_sponsor_outbox() -> None:
    dsn = _test_dsn()
    sponsor_id = 990000883001
    day_user = 990000883002
    month_user = 990000883003

    _seed_user(dsn, sponsor_id, balance=0, rank="STAR_1")
    _seed_user(dsn, day_user, balance=10, rank="ASSISTANT", sponsor_id=sponsor_id)
    _seed_user(dsn, month_user, balance=50, rank="STAR_2", sponsor_id=sponsor_id)

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        h_day = _login(client, day_user)
        r_day = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "day", "expected_price": 2},
            headers={**h_day, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_day.status_code == 200, r_day.text
        d_day = r_day.json()
        assert d_day["price"] == 2.0
        assert d_day["coins_balance"] == 8.0
        assert d_day["extended"] is False

        h_month = _login(client, month_user)
        r_month = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 40},
            headers={**h_month, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_month.status_code == 200, r_month.text
        d_month = r_month.json()
        assert d_month["price"] == 40.0
        assert d_month["coins_balance"] == 10.0

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        outbox = conn.execute(
            """
            SELECT event_type, payload
            FROM core_outbox_events
            WHERE event_type = 'subscription.purchased'
              AND aggregate_id = %s
            """,
            (str(d_month["transaction_id"]),),
        ).fetchone()
        assert outbox is not None
        assert outbox["payload"]["sponsor_id"] == sponsor_id
        assert outbox["payload"]["plan"] == "month"


def test_subscription_insufficient_balance_replay_and_extension() -> None:
    dsn = _test_dsn()
    uid = 990000883004
    _seed_user(dsn, uid, balance=3, rank="ASSISTANT")

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, uid)

        # Insufficient for month (20)
        r_fail = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 20},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_fail.status_code == 409

        # Buy day (2) with fixed key + replay
        idem = uuid.uuid4().hex
        r1 = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "day", "expected_price": 2},
            headers={**headers, "Idempotency-Key": idem},
        )
        assert r1.status_code == 200
        assert r1.json()["coins_balance"] == 1.0
        assert r1.json()["idempotent_replay"] is False

        r2 = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "day", "expected_price": 2},
            headers={**headers, "Idempotency-Key": idem},
        )
        assert r2.status_code == 200
        assert r2.json()["coins_balance"] == 1.0
        assert r2.json()["idempotent_replay"] is True

        # Top up 5 and extend while active
        with psycopg.connect(dsn) as conn:
            conn.execute("UPDATE coins_wallet SET coins_balance = 5 WHERE user_id = %s", (uid,))
            conn.commit()

        r3 = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "day", "expected_price": 2},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r3.status_code == 200
        assert r3.json()["extended"] is True
        assert r3.json()["coins_balance"] == 3.0


def test_subscription_price_changed_requires_reconfirmation() -> None:
    dsn = _test_dsn()
    uid = 990000883005
    _seed_user(dsn, uid, balance=100, rank="STAR_1")

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, uid)
        st = client.get("/api/v1/subscriptions/me").json()
        assert st["month_price"] == 20.0

        with psycopg.connect(dsn) as conn:
            conn.execute("UPDATE referral SET potential_status = 'STAR_2' WHERE user_id = %s", (uid,))
            conn.commit()

        r_stale = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 20},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_stale.status_code == 409
        assert r_stale.json()["error"]["code"] == "price_changed"
        assert r_stale.json()["error"]["details"]["current_price"] == 40.0

        r_ok = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 40},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["coins_balance"] == 60.0


def test_subscription_expiry_boundary() -> None:
    dsn = _test_dsn()
    uid = 990000883006
    _seed_user(dsn, uid, balance=10, rank="ASSISTANT")

    now = datetime.now(timezone.utc)
    end_naive = (now + timedelta(minutes=1)).replace(tzinfo=None)
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        conn.execute(
            "UPDATE users SET subscription = TRUE, date_end_subscription = %s WHERE user_id = %s",
            (end_naive, uid),
        )
        conn.commit()

        before = get_subscription_status(conn, uid, now=now)
        assert before.active is True
        _require_active_subscription(conn, uid)

        after = get_subscription_status(conn, uid, now=now + timedelta(minutes=2))
        assert after.active is False

        conn.execute(
            "UPDATE users SET date_end_subscription = %s WHERE user_id = %s",
            ((now - timedelta(minutes=1)).replace(tzinfo=None), uid),
        )
        conn.commit()
        with pytest.raises(CoreError) as exc:
            _require_active_subscription(conn, uid)
        assert exc.value.code == "subscription_required"
