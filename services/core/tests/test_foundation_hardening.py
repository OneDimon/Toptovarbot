from concurrent.futures import ThreadPoolExecutor
import os
import uuid

from fastapi.testclient import TestClient
import psycopg
from psycopg.rows import dict_row
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.delivery.operations import take_delivery
from core.delivery.schemas import TakeDeliveryRequest
from core.devtools.sign_init_data import build_init_data
from core.errors import CoreError
from core.migrate import apply_migrations
from services.worker.outbox import OutboxWorker


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    apply_migrations(_test_dsn())


def _seed_user(
    dsn: str,
    user_id: int,
    *,
    loader_ready: bool = False,
    subscription: bool = False,
) -> None:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (user_id, name, offerta, tfone, subscription, date_end_subscription)
                VALUES (
                    %s, %s, TRUE, '+70000000000', %s,
                    CASE WHEN %s THEN NOW() + INTERVAL '7 days' ELSE NULL END
                )
                ON CONFLICT (user_id) DO UPDATE SET
                    offerta = TRUE,
                    tfone = '+70000000000',
                    subscription = EXCLUDED.subscription,
                    date_end_subscription = EXCLUDED.date_end_subscription
                """,
                (user_id, f"user_{user_id}", subscription, subscription),
            )
            if loader_ready:
                cur.execute(
                    """
                    WITH ins AS (
                        INSERT INTO location_loader (user_id, name_of_place, sector, floar, address)
                        VALUES (%s, 'Садовод', 'А', '1', 'Корпус А')
                        ON CONFLICT (user_id) DO UPDATE SET name_of_place = EXCLUDED.name_of_place, sector = EXCLUDED.sector, floar = EXCLUDED.floar, address = EXCLUDED.address
                        RETURNING id
                    )
                    INSERT INTO location_loader_lines (location_loader_id, line)
                    SELECT id, '1' FROM ins
                    ON CONFLICT DO NOTHING
                    """,
                    (user_id,),
                )
            else:
                cur.execute("DELETE FROM location_loader WHERE user_id = %s", (user_id,))
        conn.commit()


def _create_order(dsn: str, buyer_id: int) -> int:
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            INSERT INTO delivery_order (buyer_id, description, address_from, address_to, status)
            VALUES (%s, 'Box', 'A', 'B', 'new')
            RETURNING id
            """,
            (buyer_id,),
        ).fetchone()
        conn.commit()
        return int(row["id"])


def test_take_delivery_requires_loader_role_and_subscription():
    dsn = _test_dsn()
    buyer_id = 996001
    no_role_id = 996002
    no_sub_id = 996003
    _seed_user(dsn, buyer_id)
    _seed_user(dsn, no_role_id, loader_ready=False, subscription=True)
    _seed_user(dsn, no_sub_id, loader_ready=True, subscription=False)
    order_id = _create_order(dsn, buyer_id)

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with pytest.raises(CoreError) as exc1:
            take_delivery(
                conn,
                TakeDeliveryRequest(order_id=order_id, loader_id=no_role_id),
                idempotency_key=f"k-{uuid.uuid4().hex}",
            )
        assert exc1.value.status_code == 403

        with pytest.raises(CoreError) as exc2:
            take_delivery(
                conn,
                TakeDeliveryRequest(order_id=order_id, loader_id=no_sub_id),
                idempotency_key=f"k-{uuid.uuid4().hex}",
            )
        assert exc2.value.status_code == 403


def test_take_delivery_parallel_same_key_and_public_endpoint(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", "test-bot-token-12345")
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-service-token-12345")
    dsn = _test_dsn()
    buyer_id = 996001
    loader_id = 996004
    _seed_user(dsn, buyer_id)
    _seed_user(dsn, loader_id, loader_ready=True, subscription=True)
    order_id = _create_order(dsn, buyer_id)
    key = f"same-{uuid.uuid4().hex}"

    def worker():
        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            return take_delivery(
                conn,
                TakeDeliveryRequest(order_id=order_id, loader_id=loader_id),
                idempotency_key=key,
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1, r2 = [f.result() for f in (pool.submit(worker), pool.submit(worker))]
    assert {r1.idempotent_replay, r2.idempotent_replay} == {False, True}

    order_id2 = _create_order(dsn, buyer_id)
    pool = DatabasePool(dsn)
    app = create_app(pool)
    with TestClient(app, base_url="https://testserver") as tc:
        init_data = build_init_data(user_id=loader_id, bot_token="test-bot-token-12345")
        login = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
        assert login.status_code == 200
        csrf = login.cookies.get("tt_csrf")
        resp = tc.post(
            f"/api/v1/deliveries/{order_id2}/take",
            headers={"X-TT-CSRF": csrf, "Idempotency-Key": f"pub-{uuid.uuid4().hex}"},
        )
        assert resp.status_code == 200
        assert resp.json()["order"]["loader_id"] == loader_id


def test_outbox_unhandled_and_token_sanitization():
    worker = OutboxWorker(bot_token="123456:SECRET_TOKEN_XYZ", channel="@test")
    status, err = worker.deliver_event({"event_type": "unknown.event", "payload": {}})
    assert status == "unhandled"
    assert "unknown.event" in (err or "")

    sanitized = worker._sanitize_error("https://api.telegram.org/bot123456:SECRET_TOKEN_XYZ/sendMessage failed")
    assert "SECRET_TOKEN_XYZ" not in sanitized
    assert "bot***" in sanitized


def test_empty_service_token_returns_503(monkeypatch):
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "")
    pool = DatabasePool(_test_dsn())
    app = create_app(pool)
    with TestClient(app, base_url="https://testserver") as tc:
        resp = tc.get("/internal/v1/health", headers={"Authorization": "Bearer anything"})
        assert resp.status_code == 503
