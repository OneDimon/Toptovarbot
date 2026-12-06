from concurrent.futures import ThreadPoolExecutor
import os
import uuid

from fastapi.testclient import TestClient
import psycopg
from psycopg.rows import dict_row
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.delivery.operations import create_delivery, get_buyer_delivery, list_buyer_deliveries, take_delivery
from core.delivery.schemas import CreateDeliveryRequest, TakeDeliveryRequest
from core.errors import CoreError
from core.migrate import apply_migrations


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv(
            "CORE_DATABASE_URL",
            "postgresql://postgres@127.0.0.1:5432/toptovar_test",
        ),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    dsn = _test_dsn()
    apply_migrations(dsn)
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    name VARCHAR(255)
                )
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS delivery_order (
                    id BIGSERIAL PRIMARY KEY,
                    buyer_id BIGINT NOT NULL REFERENCES users(user_id),
                    loader_id BIGINT REFERENCES users(user_id),
                    seller_id BIGINT REFERENCES users(user_id),
                    description TEXT NOT NULL,
                    address_from VARCHAR(500) NOT NULL,
                    address_to VARCHAR(500) NOT NULL,
                    status VARCHAR(50) NOT NULL DEFAULT 'new',
                    photo_done TEXT,
                    comment_done TEXT,
                    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    taken_at TIMESTAMP WITHOUT TIME ZONE,
                    in_progress_at TIMESTAMP WITHOUT TIME ZONE,
                    done_at TIMESTAMP WITHOUT TIME ZONE
                )
                """
            )
            cur.execute(
                """
                INSERT INTO users (user_id, name, offerta, tfone, subscription, date_end_subscription)
                VALUES
                    (900001, 'Test Buyer', TRUE, '+70000000001', FALSE, NULL),
                    (900002, 'Loader A', TRUE, '+70000000002', TRUE, NOW() + INTERVAL '7 days'),
                    (900003, 'Loader B', TRUE, '+70000000003', TRUE, NOW() + INTERVAL '7 days')
                ON CONFLICT (user_id) DO UPDATE SET
                    offerta = EXCLUDED.offerta,
                    tfone = EXCLUDED.tfone,
                    subscription = EXCLUDED.subscription,
                    date_end_subscription = EXCLUDED.date_end_subscription
                """
            )
            cur.execute(
                """
                WITH ins AS (
                    INSERT INTO location_loader (user_id, name_of_place, sector, floar, address)
                    VALUES (900002, 'Садовод', 'А', '1', 'Корпус А'), (900003, 'Садовод', 'Б', '2', 'Корпус Б')
                    ON CONFLICT (user_id) DO UPDATE SET name_of_place = EXCLUDED.name_of_place, sector = EXCLUDED.sector, floar = EXCLUDED.floar, address = EXCLUDED.address
                    RETURNING id
                )
                INSERT INTO location_loader_lines (location_loader_id, line)
                SELECT id, '1' FROM ins
                ON CONFLICT DO NOTHING
                """
            )
        conn.commit()


def _create_order(dsn: str) -> int:
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO delivery_order (buyer_id, description, address_from, address_to, status)
                VALUES (900001, 'Test box', 'A1', 'B2', 'new')
                RETURNING id
                """
            )
            row = cur.fetchone()
            assert row is not None
            order_id = int(row["id"])
        conn.commit()
    return order_id


def test_health_and_internal_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-secret-token")
    pool = DatabasePool(_test_dsn())
    app = create_app(pool)

    with TestClient(app) as client:
        r_pub = client.get("/api/v1/health")
        assert r_pub.status_code == 200
        assert r_pub.json()["status"] == "ok"

        r_unauth = client.get("/internal/v1/health")
        assert r_unauth.status_code == 401
        assert r_unauth.json()["error"]["code"] == "unauthorized"

        r_bad = client.get(
            "/internal/v1/health",
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert r_bad.status_code == 403
        assert r_bad.json()["error"]["code"] == "forbidden"

        r_ok = client.get(
            "/internal/v1/health",
            headers={"Authorization": "Bearer test-secret-token"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "ok"


def test_take_delivery_idempotency_and_conflict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-secret-token")
    dsn = _test_dsn()
    order_id = _create_order(dsn)
    idem_key = f"take-{uuid.uuid4()}"

    pool = DatabasePool(dsn)
    app = create_app(pool)

    with TestClient(app) as client:
        headers = {
            "Authorization": "Bearer test-secret-token",
            "Idempotency-Key": idem_key,
        }
        r1 = client.post(
            "/internal/v1/delivery/take",
            json={"order_id": order_id, "loader_id": 900002},
            headers=headers,
        )
        assert r1.status_code == 200
        body1 = r1.json()
        assert body1["order"]["status"] == "taken"
        assert body1["order"]["loader_id"] == 900002
        assert body1["idempotent_replay"] is False

        r2 = client.post(
            "/internal/v1/delivery/take",
            json={"order_id": order_id, "loader_id": 900002},
            headers=headers,
        )
        assert r2.status_code == 200
        body2 = r2.json()
        assert body2["idempotent_replay"] is True
        assert body2["outbox_event_id"] == body1["outbox_event_id"]

        r3 = client.post(
            "/internal/v1/delivery/take",
            json={"order_id": order_id, "loader_id": 900003},
            headers=headers,
        )
        assert r3.status_code == 409
        assert r3.json()["error"]["code"] == "delivery_not_available"


def test_take_delivery_concurrent_two_connections() -> None:
    dsn = _test_dsn()
    order_id = _create_order(dsn)

    def attempt(loader_id: int) -> str:
        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            try:
                take_delivery(
                    conn,
                    TakeDeliveryRequest(order_id=order_id, loader_id=loader_id),
                    idempotency_key=f"concurrent-{uuid.uuid4()}",
                )
                return "ok"
            except CoreError as exc:
                return exc.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(attempt, 900002)
        f2 = executor.submit(attempt, 900003)
        results = sorted([f1.result(), f2.result()])

    assert results == ["delivery_not_available", "ok"]


def test_take_delivery_rollback_on_error_between_writes() -> None:
    dsn = _test_dsn()
    order_id = _create_order(dsn)
    idem_key = f"rollback-{uuid.uuid4()}"

    def boom() -> None:
        raise RuntimeError("Simulated failure before outbox insert")

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with pytest.raises(RuntimeError, match="Simulated failure"):
            take_delivery(
                conn,
                TakeDeliveryRequest(order_id=order_id, loader_id=900002),
                idempotency_key=idem_key,
                before_outbox_hook=boom,
            )

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status, loader_id FROM delivery_order WHERE id = %s",
                (order_id,),
            )
            order_row = cur.fetchone()
            assert order_row is not None
            assert order_row["status"] == "new"
            assert order_row["loader_id"] is None

            cur.execute(
                "SELECT 1 FROM core_idempotency WHERE idempotency_key = %s",
                (idem_key,),
            )
            assert cur.fetchone() is None

            cur.execute(
                "SELECT 1 FROM core_outbox WHERE aggregate_type = 'delivery_order' AND aggregate_id = %s",
                (str(order_id),),
            )
            assert cur.fetchone() is None



def test_create_delivery_concurrent_replay_and_history_isolation():
    dsn = _test_dsn()
    key = uuid.uuid4().hex
    payload = CreateDeliveryRequest(description="Box", address_from="A", address_to="B")

    def create_for(buyer_id):
        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            return create_delivery(conn, buyer_id, payload, key)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, replay = executor.map(create_for, (900001, 900001))
    other = create_for(900002)
    assert first.id == replay.id
    assert other.id != first.id
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        assert first.id in {order.id for order in list_buyer_deliveries(conn, 900001)}
        assert first.id not in {order.id for order in list_buyer_deliveries(conn, 900002)}
        assert get_buyer_delivery(conn, 900001, first.id).id == first.id
        with pytest.raises(CoreError, match="Заявка не найдена"):
            get_buyer_delivery(conn, 900002, first.id)
        changed = payload.model_copy(update={"description": "Different"})
        with pytest.raises(CoreError, match="Подтверждение уже использовано"):
            create_delivery(conn, 900001, changed, key)
