from datetime import date
from decimal import Decimal
import json
import logging
import os
import uuid

from fastapi.testclient import TestClient
import psycopg
from psycopg.rows import dict_row
import pytest

from core.activity_log import record_activity_event
from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.errors import CoreError
from core.migrate import apply_migrations
from core.payments.stub import StubPaymentService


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
    rights: str = "user",
    rank: str = "ASSISTANT",
) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights, subscription, date_end_subscription)
            VALUES (%s, %s, TRUE, '+79990001122', 'Москва', %s, FALSE, NULL)
            ON CONFLICT (user_id) DO UPDATE SET
                rights = EXCLUDED.rights,
                subscription = FALSE,
                date_end_subscription = NULL
            """,
            (user_id, f"ActivityUser {user_id}", rights),
        )
        conn.execute("DELETE FROM withdrawal_requests WHERE user_id = %s", (user_id,))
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
            (user_id, str(user_id), user_id, rank, rank),
        )
        conn.execute(
            "DELETE FROM core_activity_events WHERE actor_user_id = %s OR subject_user_id = %s",
            (user_id, user_id),
        )
        conn.commit()


def _login(client: TestClient, user_id: int) -> dict[str, str]:
    bot_token = os.getenv("BOT_TOKEN", "test-bot-token")
    init_data = build_init_data(user_id=user_id, bot_token=bot_token)
    resp = client.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200, resp.text
    csrf = client.cookies.get("tt_csrf", "")
    return {"X-TT-CSRF": csrf, "Origin": "https://testserver"}


def _fetch_events(dsn: str, *, entity_id: str | None = None, user_id: int | None = None) -> list[dict]:
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        if entity_id is not None:
            return conn.execute(
                "SELECT * FROM core_activity_events WHERE entity_id = %s ORDER BY id ASC",
                (entity_id,),
            ).fetchall()
        assert user_id is not None
        return conn.execute(
            """
            SELECT * FROM core_activity_events
            WHERE actor_user_id = %s OR subject_user_id = %s
            ORDER BY id ASC
            """,
            (user_id, user_id),
        ).fetchall()


def test_tc_4_1_topup_activity_events_and_rejections(monkeypatch) -> None:
    """TC-4.1: Topup created -> completed -> replay, failed, cancelled, refunded, rejections, and rollback atomicity."""
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid = 990000891001
    other_uid = 990000891002
    _seed_user(dsn, uid, balance=0)
    _seed_user(dsn, other_uid, balance=0)

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, uid)

        # POS: pending -> completed -> replay -> refunded
        p1 = client.post("/api/v1/wallet/topup/stub", json={"amount": 40}, headers=headers)
        assert p1.status_code == 200, p1.text
        pid1 = p1.json()["payment_id"]
        rub1 = Decimal(str(p1.json()["rub_amount"]))

        ok1 = client.post(
            f"/api/v1/wallet/topup/stub/{pid1}/simulate",
            json={"status": "completed"},
            headers=headers,
        )
        assert ok1.status_code == 200, ok1.text
        assert ok1.json()["coins_balance"] == 40.0

        # IDEMP: replay
        rep1 = client.post(
            f"/api/v1/wallet/topup/stub/{pid1}/simulate",
            json={"status": "completed"},
            headers=headers,
        )
        assert rep1.status_code == 200, rep1.text
        assert rep1.json()["idempotent_replay"] is True

        # POS: completed -> refunded
        ref1 = client.post(
            f"/api/v1/wallet/topup/stub/{pid1}/simulate",
            json={"status": "refunded"},
            headers=headers,
        )
        assert ref1.status_code == 200, ref1.text
        assert ref1.json()["coins_balance"] == 0.0

        # NEG: invalid transition refunded -> completed (409)
        inv1 = client.post(
            f"/api/v1/wallet/topup/stub/{pid1}/simulate",
            json={"status": "completed"},
            headers=headers,
        )
        assert inv1.status_code == 409

        # NEG: failed and cancelled flows
        p2 = client.post("/api/v1/wallet/topup/stub", json={"amount": 25}, headers=headers)
        assert p2.status_code == 200
        pid2 = p2.json()["payment_id"]
        rub2 = Decimal(str(p2.json()["rub_amount"]))
        assert client.post(
            f"/api/v1/wallet/topup/stub/{pid2}/simulate",
            json={"status": "failed"},
            headers=headers,
        ).status_code == 200

        p3 = client.post("/api/v1/wallet/topup/stub", json={"amount": 15}, headers=headers)
        assert p3.status_code == 200
        pid3 = p3.json()["payment_id"]
        rub3 = Decimal(str(p3.json()["rub_amount"]))
        assert client.post(
            f"/api/v1/wallet/topup/stub/{pid3}/simulate",
            json={"status": "cancelled"},
            headers=headers,
        ).status_code == 200

        # NEG: payment_not_found (404)
        missing_pid = f"stub-missing-{uuid.uuid4().hex[:8]}"
        r_404 = client.post(
            f"/api/v1/wallet/topup/stub/{missing_pid}/simulate",
            json={"status": "completed"},
            headers=headers,
        )
        assert r_404.status_code == 404

        # SEC: foreign payment (403)
        other_headers = _login(client, other_uid)
        r_403 = client.post(
            f"/api/v1/wallet/topup/stub/{pid1}/simulate",
            json={"status": "completed"},
            headers=other_headers,
        )
        assert r_403.status_code == 403

    events_p1 = _fetch_events(dsn, entity_id=pid1)
    assert [(e["event_name"], e["status"]) for e in events_p1] == [
        ("topup.created", "pending"),
        ("topup.completed", "ok"),
        ("topup.replay", "replay"),
        ("topup.refunded", "ok"),
        ("topup.rejected", "rejected"),
        ("topup.rejected", "rejected"),
    ]
    created_ev, completed_ev, replay_ev, refunded_ev, invalid_ev, forbidden_ev = events_p1
    assert Decimal(created_ev["amount_coins"]) == Decimal("40.00")
    assert Decimal(created_ev["amount_rub"]) == rub1
    assert Decimal(created_ev["balance_before"]) == Decimal("0.00")
    assert Decimal(created_ev["balance_after"]) == Decimal("0.00")

    assert Decimal(completed_ev["amount_coins"]) == Decimal("40.00")
    assert Decimal(completed_ev["amount_rub"]) == rub1
    assert Decimal(completed_ev["balance_before"]) == Decimal("0.00")
    assert Decimal(completed_ev["balance_after"]) == Decimal("40.00")

    assert Decimal(replay_ev["balance_before"]) == Decimal("40.00")
    assert Decimal(replay_ev["balance_after"]) == Decimal("40.00")

    assert Decimal(refunded_ev["amount_coins"]) == Decimal("40.00")
    assert Decimal(refunded_ev["amount_rub"]) == rub1
    assert Decimal(refunded_ev["balance_before"]) == Decimal("40.00")
    assert Decimal(refunded_ev["balance_after"]) == Decimal("0.00")

    assert invalid_ev["metadata"]["reason"] == "invalid_payment_transition"
    assert forbidden_ev["metadata"]["reason"] == "forbidden"
    assert forbidden_ev["actor_user_id"] == other_uid
    assert forbidden_ev["subject_user_id"] == uid

    events_p2 = _fetch_events(dsn, entity_id=pid2)
    assert [(e["event_name"], e["status"]) for e in events_p2] == [
        ("topup.created", "pending"),
        ("topup.failed", "failed"),
    ]
    assert Decimal(events_p2[1]["amount_coins"]) == Decimal("25.00")
    assert Decimal(events_p2[1]["amount_rub"]) == rub2
    assert Decimal(events_p2[1]["balance_before"]) == Decimal("0.00")
    assert Decimal(events_p2[1]["balance_after"]) == Decimal("0.00")

    events_p3 = _fetch_events(dsn, entity_id=pid3)
    assert [(e["event_name"], e["status"]) for e in events_p3] == [
        ("topup.created", "pending"),
        ("topup.cancelled", "failed"),
    ]
    assert Decimal(events_p3[1]["amount_coins"]) == Decimal("15.00")
    assert Decimal(events_p3[1]["amount_rub"]) == rub3

    events_missing = _fetch_events(dsn, entity_id=missing_pid)
    assert len(events_missing) == 1
    assert events_missing[0]["event_name"] == "topup.rejected"
    assert events_missing[0]["metadata"]["reason"] == "payment_not_found"
    assert events_missing[0]["actor_user_id"] == uid

    # DATA: rollback atomicity & insufficient_balance on refund
    svc = StubPaymentService()
    boom_pid = f"stub-boom-{uuid.uuid4().hex[:8]}"

    def _boom() -> None:
        raise RuntimeError("boom")

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with pytest.raises(RuntimeError, match="boom"):
            svc.handle_event(
                conn,
                user_id=uid,
                payment_method="stub",
                payment_id=boom_pid,
                amount=Decimal("10"),
                status="completed",
                before_wallet_hook=_boom,
            )
    assert _fetch_events(dsn, entity_id=boom_pid) == []

    # Insufficient balance on refund
    pid_insuf = f"stub-insuf-{uuid.uuid4().hex[:8]}"
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        svc.handle_event(
            conn,
            user_id=uid,
            payment_method="stub",
            payment_id=pid_insuf,
            amount=Decimal("20"),
            status="completed",
        )
        conn.execute("UPDATE coins_wallet SET coins_balance = 5 WHERE user_id = %s", (uid,))
        conn.commit()
        with pytest.raises(CoreError) as exc_info:
            svc.handle_event(
                conn,
                user_id=uid,
                payment_method="stub",
                payment_id=pid_insuf,
                amount=Decimal("20"),
                status="refunded",
            )
        assert exc_info.value.code == "insufficient_balance"

    insuf_events = _fetch_events(dsn, entity_id=pid_insuf)
    assert [(e["event_name"], e["status"]) for e in insuf_events] == [
        ("topup.completed", "ok"),
        ("topup.rejected", "rejected"),
    ]
    assert insuf_events[1]["metadata"]["reason"] == "insufficient_balance"


def test_tc_4_2_subscription_activity_events_and_rollback_persistence() -> None:
    """TC-4.2: Subscription purchased, extended, replay, and rejected events surviving rollback."""
    dsn = _test_dsn()
    uid = 990000892001
    _seed_user(dsn, uid, balance=30, rank="ASSISTANT")

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, uid)
        k1 = uuid.uuid4().hex

        # POS: purchase month (20 coins)
        r1 = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 20},
            headers={**headers, "Idempotency-Key": k1},
        )
        assert r1.status_code == 200, r1.text
        assert r1.json()["coins_balance"] == 10.0

        # IDEMP: replay
        r1_rep = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 20},
            headers={**headers, "Idempotency-Key": k1},
        )
        assert r1_rep.status_code == 200, r1_rep.text
        assert r1_rep.json()["idempotent_replay"] is True

        # NEG: idempotency_conflict (409)
        r_conflict = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "day", "expected_price": 2},
            headers={**headers, "Idempotency-Key": k1},
        )
        assert r_conflict.status_code == 409

        # POS: extend with day (2 coins)
        k2 = uuid.uuid4().hex
        r2 = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "day", "expected_price": 2},
            headers={**headers, "Idempotency-Key": k2},
        )
        assert r2.status_code == 200, r2.text
        assert r2.json()["extended"] is True
        assert r2.json()["coins_balance"] == 8.0

        # NEG: price_changed (409)
        r_price = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 15},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_price.status_code == 409

        # NEG: insufficient_balance (409) -> wallet stays 8
        r_bal = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 20},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_bal.status_code == 409
        assert client.get("/api/v1/wallet").json()["coins_balance"] == 8.0

    events = _fetch_events(dsn, user_id=uid)
    assert [(e["event_name"], e["status"]) for e in events] == [
        ("subscription.purchased", "ok"),
        ("subscription.replay", "replay"),
        ("subscription.rejected", "rejected"),
        ("subscription.extended", "ok"),
        ("subscription.rejected", "rejected"),
        ("subscription.rejected", "rejected"),
    ]
    purchased, _, conflict_ev, extended_ev, price_ev, bal_ev = events
    assert Decimal(purchased["amount_coins"]) == Decimal("20.00")
    assert Decimal(purchased["balance_before"]) == Decimal("30.00")
    assert Decimal(purchased["balance_after"]) == Decimal("10.00")
    assert purchased["metadata"]["extended"] is False
    assert purchased["metadata"]["rank"] == "ASSISTANT"

    assert conflict_ev["metadata"]["reason"] == "idempotency_conflict"
    assert Decimal(extended_ev["amount_coins"]) == Decimal("2.00")
    assert Decimal(extended_ev["balance_before"]) == Decimal("10.00")
    assert Decimal(extended_ev["balance_after"]) == Decimal("8.00")
    assert extended_ev["metadata"]["extended"] is True
    assert price_ev["metadata"]["reason"] == "price_changed"
    assert bal_ev["metadata"]["reason"] == "insufficient_balance"


def test_withdrawal_activity_events_and_rejections(monkeypatch) -> None:
    """Withdrawal requested, replay, approved, rejected_by_admin, and rollback-safe rejections."""
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid = 990000893001
    admin_uid = 990000893002
    _seed_user(dsn, uid, balance=50, rights="user")
    _seed_user(dsn, admin_uid, balance=0, rights="admin")

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        u_headers = _login(client, uid)

        # NEG: insufficient_balance -> 409, balance stays 50, event persisted
        r_insuf = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 100, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**u_headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_insuf.status_code == 409
        assert client.get("/api/v1/wallet").json()["coins_balance"] == 50.0

        # POS: request 20
        wk1 = uuid.uuid4().hex
        r_req1 = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 20, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**u_headers, "Idempotency-Key": wk1},
        )
        assert r_req1.status_code == 200, r_req1.text
        wd1_id = r_req1.json()["id"]
        assert r_req1.json()["coins_balance"] == 30.0

        # IDEMP: replay
        r_rep = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 20, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**u_headers, "Idempotency-Key": wk1},
        )
        assert r_rep.status_code == 200
        assert r_rep.json()["idempotent_replay"] is True

        # NEG: idempotency_conflict
        r_conf = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 15, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**u_headers, "Idempotency-Key": wk1},
        )
        assert r_conf.status_code == 409

        # Second request 15 (to reject by admin)
        r_req2 = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 15, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**u_headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert r_req2.status_code == 200, r_req2.text
        wd2_id = r_req2.json()["id"]
        assert r_req2.json()["coins_balance"] == 15.0

        a_headers = _login(client, admin_uid)
        # POS: approve wd1
        r_app = client.post(
            f"/api/v1/wallet/withdrawals/{wd1_id}/resolve",
            json={"decision": "approve", "comment": "ok"},
            headers=a_headers,
        )
        assert r_app.status_code == 200, r_app.text

        # NEG: invalid_withdrawal_transition (reject already approved wd1)
        r_inv = client.post(
            f"/api/v1/wallet/withdrawals/{wd1_id}/resolve",
            json={"decision": "reject", "comment": "late"},
            headers=a_headers,
        )
        assert r_inv.status_code == 409

        # POS: reject wd2 -> refund 15 coins (balance 15 -> 30)
        r_rej = client.post(
            f"/api/v1/wallet/withdrawals/{wd2_id}/resolve",
            json={"decision": "reject", "comment": "bad wallet"},
            headers=a_headers,
        )
        assert r_rej.status_code == 200, r_rej.text

        _login(client, uid)
        assert client.get("/api/v1/wallet").json()["coins_balance"] == 30.0

    events = _fetch_events(dsn, user_id=uid)
    assert [(e["event_name"], e["status"]) for e in events] == [
        ("withdrawal.rejected", "rejected"),
        ("withdrawal.requested", "pending"),
        ("withdrawal.replay", "replay"),
        ("withdrawal.rejected", "rejected"),
        ("withdrawal.requested", "pending"),
        ("withdrawal.approved", "ok"),
        ("withdrawal.rejected", "rejected"),
        ("withdrawal.rejected_by_admin", "ok"),
    ]
    insuf_ev, req1_ev, _, conf_ev, _, app_ev, inv_ev, rej_ev = events
    assert insuf_ev["metadata"]["reason"] == "insufficient_balance"
    assert Decimal(req1_ev["balance_before"]) == Decimal("50.00")
    assert Decimal(req1_ev["balance_after"]) == Decimal("30.00")
    assert req1_ev["entity_id"] == str(wd1_id)
    assert conf_ev["metadata"]["reason"] == "idempotency_conflict"
    assert app_ev["actor_user_id"] == admin_uid
    assert app_ev["subject_user_id"] == uid
    assert inv_ev["metadata"]["reason"] == "invalid_withdrawal_transition"
    assert inv_ev["metadata"]["current_status"] == "completed"
    assert rej_ev["actor_user_id"] == admin_uid
    assert rej_ev["subject_user_id"] == uid
    assert Decimal(rej_ev["balance_before"]) == Decimal("15.00")
    assert Decimal(rej_ev["balance_after"]) == Decimal("30.00")


def test_tc_4_3_admin_activity_events_rbac_summary_filters_and_sanitization(monkeypatch, caplog) -> None:
    """TC-4.3: Non-admin 403, admin filtered list & /summary aggregates, and secret sanitization."""
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    ordinary_uid = 990000894001
    admin_uid = 990000894002
    _seed_user(dsn, ordinary_uid, balance=10, rights="user", rank="ASSISTANT")
    _seed_user(dsn, admin_uid, balance=0, rights="admin")

    with psycopg.connect(dsn) as conn:
        conn.execute("DELETE FROM core_activity_events")
        conn.commit()

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        # SEC: non-admin receives 403 on list & summary
        u_headers = _login(client, ordinary_uid)
        assert client.get("/api/v1/admin/activity-events").status_code == 403
        assert client.get("/api/v1/admin/activity-events/summary").status_code == 403

        # Generate real domain events for aggregates
        p_resp = client.post("/api/v1/wallet/topup/stub", json={"amount": 40}, headers=u_headers)
        assert p_resp.status_code == 200
        pid = p_resp.json()["payment_id"]
        rub_val = p_resp.json()["rub_amount"]
        assert client.post(
            f"/api/v1/wallet/topup/stub/{pid}/simulate",
            json={"status": "completed"},
            headers=u_headers,
        ).status_code == 200

        # Purchase month (20 coins)
        assert client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 20},
            headers={**u_headers, "Idempotency-Key": uuid.uuid4().hex},
        ).status_code == 200

        # Withdrawal requested (15 coins -> approved) + requested (10 coins -> pending)
        w1 = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 15, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**u_headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert w1.status_code == 200
        w1_id = w1.json()["id"]

        w2 = client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 10, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**u_headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert w2.status_code == 200

        # Withdrawal rejection (insufficient_balance)
        assert client.post(
            "/api/v1/wallet/withdrawals",
            json={"coins_amount": 500, "wallet_type": "usdt_trc20", "wallet_address": "T1234567890"},
            headers={**u_headers, "Idempotency-Key": uuid.uuid4().hex},
        ).status_code == 409

        # Admin approves w1
        a_headers = _login(client, admin_uid)
        assert client.post(
            f"/api/v1/wallet/withdrawals/{w1_id}/resolve",
            json={"decision": "approve"},
            headers=a_headers,
        ).status_code == 200

        # Secret/token sanitization in metadata & toptovar.activity JSON logger
        raw_secret = "super-secret-value-xyz"
        raw_bot_token = "bot999111222:AAABBBCCC_secret_token"
        raw_password = "raw-password-987"
        raw_bearer = "Bearer eyJhbGciOiJIUzI1NiJ9.secretpayload"
        with caplog.at_level(logging.INFO, logger="toptovar.activity"):
            with psycopg.connect(dsn, row_factory=dict_row) as conn:
                saved = record_activity_event(
                    conn,
                    event_category="system",
                    event_name="system.sanitization_check",
                    status="ok",
                    actor_user_id=admin_uid,
                    metadata={
                        "secret": raw_secret,
                        "bot_token": raw_bot_token,
                        "password": raw_password,
                        "nested": {"note": f"auth {raw_bearer} and {raw_bot_token}"},
                    },
                )
                conn.commit()

        assert saved is not None
        assert saved["metadata"]["secret"] == "[REDACTED]"
        assert saved["metadata"]["bot_token"] == "[REDACTED]"
        assert saved["metadata"]["password"] == "[REDACTED]"
        assert "[REDACTED]" in saved["metadata"]["nested"]["note"]
        for sensitive in (raw_secret, raw_bot_token, raw_password, "eyJhbGciOiJIUzI1NiJ9.secretpayload"):
            assert sensitive not in caplog.text
            assert sensitive not in json.dumps(saved["metadata"])

        # Validate structured JSON log entry
        activity_records = [r for r in caplog.records if r.name == "toptovar.activity"]
        assert activity_records
        parsed_log = json.loads(activity_records[-1].message)
        assert parsed_log["event_name"] == "system.sanitization_check"
        assert parsed_log["metadata"]["secret"] == "[REDACTED]"

        # Admin filtered list
        today_str = date.today().isoformat()
        all_resp = client.get(f"/api/v1/admin/activity-events?date_from={today_str}&date_to={today_str}")
        assert all_resp.status_code == 200, all_resp.text
        assert all_resp.json()["total"] == 8

        topup_resp = client.get("/api/v1/admin/activity-events?category=topup&event_name=topup.completed")
        assert topup_resp.status_code == 200
        assert topup_resp.json()["total"] == 1
        assert topup_resp.json()["items"][0]["amount_coins"] == 40.0

        rej_resp = client.get(f"/api/v1/admin/activity-events?status=rejected&user_id={ordinary_uid}")
        assert rej_resp.status_code == 200
        assert rej_resp.json()["total"] == 1
        assert rej_resp.json()["items"][0]["metadata"]["reason"] == "insufficient_balance"

        # BND: pagination & invalid date
        page_resp = client.get("/api/v1/admin/activity-events?limit=2&offset=1")
        assert page_resp.status_code == 200
        assert len(page_resp.json()["items"]) == 2
        assert page_resp.json()["total"] == 8
        assert client.get("/api/v1/admin/activity-events?date_from=not-a-date").status_code == 400

        # NEU: filter matching nothing
        empty_resp = client.get("/api/v1/admin/activity-events?event_name=nonexistent.event")
        assert empty_resp.status_code == 200
        assert empty_resp.json() == {"total": 0, "items": []}

        # Admin /summary aggregates
        summary_resp = client.get("/api/v1/admin/activity-events/summary")
        assert summary_resp.status_code == 200, summary_resp.text
        summary = summary_resp.json()
        assert summary["total_events"] == 8
        assert summary["by_category"] == {
            "topup": 2,
            "subscription": 1,
            "withdrawal": 4,
            "system": 1,
        }
        assert summary["by_status"] == {
            "pending": 3,
            "ok": 4,
            "rejected": 1,
        }
        assert summary["rejections_by_reason"] == {"insufficient_balance": 1}
        assert summary["topup_completed_coins"] == 40.0
        assert summary["topup_completed_rub"] == float(rub_val)
        assert summary["subscription_coins"] == 20.0
        assert summary["withdrawal_approved_coins"] == 15.0
        assert summary["withdrawal_pending_coins"] == 25.0
