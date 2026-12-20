from datetime import datetime, timedelta, timezone
import os
import uuid

import httpx
import psycopg
from psycopg.rows import dict_row
import pytest

from core.migrate import apply_migrations
from core.payments.withdrawals import create_withdrawal_request, resolve_withdrawal_request
from core.publication.repository import PublicationRepository
from core.reviews.operations import get_public_profile
from core.verification.operations import request_verification
from services.worker.outbox import OutboxWorker


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    os.environ.setdefault("BOT_TOKEN", "test-bot-token")
    apply_migrations(_test_dsn())


def test_outbox_worker_handlers_and_survey_isolation(monkeypatch) -> None:
    sent: list[dict] = []

    class FakeResp:
        status_code = 200

        def json(self):
            return {"ok": True}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, data=None, files=None):
            sent.append({"url": url, "json": json})
            return FakeResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)
    monkeypatch.setenv("ADMIN_TG_ID", "999999")

    worker = OutboxWorker(bot_token="123:test-token")

    st1, err1 = worker.deliver_event({
        "event_type": "subscription.purchased",
        "payload": {"sponsor_id": 111, "plan": "month", "price": 40},
    })
    assert (st1, err1) == ("published", None)

    st2, err2 = worker.deliver_event({
        "event_type": "withdrawal.requested",
        "payload": {"request_id": 5, "coins_amount": 20, "wallet_type": "usdt_trc20"},
    })
    assert (st2, err2) == ("published", None)

    st3, err3 = worker.deliver_event({
        "event_type": "location_check.decided",
        "payload": {"check_id": 7, "loader_id": 222, "decision": "approved", "comment": "Ок"},
    })
    assert (st3, err3) == ("published", None)

    st4, err4 = worker.deliver_event({
        "event_type": "delivery.completed",
        "payload": {
            "buyer_id": 333,
            "order_id": 88,
            "photo_done": "/api/v1/deliveries/photos/abc",
            "comment_done": "Готово",
        },
    })
    assert (st4, err4) == ("published", None)
    assert len(sent) == 4
    assert sent[3]["url"].endswith("/sendMessage")

    # Verify claim_outbox_events does not steal aggregate_type='survey'
    dsn = _test_dsn()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        conn.execute("DELETE FROM core_outbox WHERE aggregate_type = 'survey' AND aggregate_id = 'test-survey-99'")
        conn.execute(
            """
            INSERT INTO core_outbox (event_type, aggregate_type, aggregate_id, payload)
            VALUES ('survey.final_results', 'survey', 'test-survey-99', '{"survey_id": 99}'::jsonb)
            """
        )
        conn.commit()
        claimed = PublicationRepository().claim_outbox_events(conn, limit=50)
        assert all(ev["aggregate_type"] != "survey" for ev in claimed)
        conn.execute("DELETE FROM core_outbox WHERE aggregate_type = 'survey' AND aggregate_id = 'test-survey-99'")
        conn.commit()


def test_request_verification_expires_stale_pending_row() -> None:
    dsn = _test_dsn()
    seller_id = 990000885001
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights, organization)
            VALUES (%s, 'StaleVerSeller', TRUE, '+79990001122', 'Москва', 'user', 'ООО Тест')
            ON CONFLICT (user_id) DO UPDATE SET organization = EXCLUDED.organization
            """,
            (seller_id,),
        )
        conn.execute("DELETE FROM verification_tasks WHERE seller_id = %s", (seller_id,))
        conn.execute("DELETE FROM location WHERE user_id = %s", (seller_id,))
        conn.execute("DELETE FROM contacts WHERE user_id = %s", (seller_id,))
        conn.execute(
            "INSERT INTO location (user_id, name_of_place, sector, floar, line, place, photo, verified) VALUES (%s, 'р-к Садовод', 'А', '1', '1', '10', 'img/seller_location.jpg', TRUE)",
            (seller_id,),
        )
        conn.execute(
            "INSERT INTO contacts (user_id, contacts, contacts_type) VALUES (%s, '@s1', 'telegram'), (%s, '+79991234567', 'whatsapp_link')",
            (seller_id, seller_id),
        )
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(tzinfo=None)
        conn.execute(
            """
            INSERT INTO verification_tasks (seller_id, status, expires_at)
            VALUES (%s, 'pending', %s)
            """,
            (seller_id, past),
        )
        conn.commit()

        res = request_verification(conn, seller_id=seller_id)
        assert res.task_id > 0

        profile = get_public_profile(conn, seller_id)
        assert profile.is_verified_seller is True


def test_resolve_withdrawal_updates_coin_transaction_status(monkeypatch) -> None:
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid = 990000885002
    admin_id = 990000885003
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights)
            VALUES (%s, 'WdTxUser', TRUE, '+79990001122', 'Москва', 'user'),
                   (%s, 'WdTxAdmin', TRUE, '+79990001122', 'Москва', 'admin')
            ON CONFLICT (user_id) DO UPDATE SET rights = EXCLUDED.rights
            """,
            (uid, admin_id),
        )
        conn.execute("DELETE FROM withdrawal_requests WHERE user_id = %s", (uid,))
        conn.execute("DELETE FROM coin_transactions WHERE user_id = %s", (uid,))
        conn.execute("DELETE FROM coins_wallet WHERE user_id = %s", (uid,))
        conn.execute("INSERT INTO coins_wallet (user_id, coins_balance) VALUES (%s, 50)", (uid,))
        conn.commit()

        wd = create_withdrawal_request(
            conn,
            user_id=uid,
            coins_amount=15,
            wallet_type="usdt_trc20",
            wallet_address="T1234567890",
            idempotency_key=uuid.uuid4().hex,
        )
        resolve_withdrawal_request(conn, actor_user_id=admin_id, request_id=wd["id"], decision="approve")

        tx = conn.execute(
            "SELECT status, completed_at FROM coin_transactions WHERE user_id = %s AND type = 'withdrawal' ORDER BY id DESC LIMIT 1",
            (uid,),
        ).fetchone()
        assert tx["status"] == "completed"
        assert tx["completed_at"] is not None
