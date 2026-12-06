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
from services.worker.outbox import OutboxWorker


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    apply_migrations(_test_dsn())


def _seed_user(dsn: str, user_id: int, *, loader_ready: bool = False, subscription: bool = False, expired: bool = False) -> None:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (user_id, name, offerta, tfone, city, subscription, date_end_subscription)
                VALUES (
                    %s, %s, TRUE, '+70000000000', 'Москва', %s,
                    CASE
                        WHEN %s THEN NOW() - INTERVAL '1 day'
                        WHEN %s THEN NOW() + INTERVAL '7 days'
                        ELSE NULL
                    END
                )
                ON CONFLICT (user_id) DO UPDATE SET
                    offerta = TRUE,
                    tfone = '+70000000000',
                    city = 'Москва',
                    subscription = EXCLUDED.subscription,
                    date_end_subscription = EXCLUDED.date_end_subscription
                """,
                (user_id, f"user_{user_id}", subscription, expired, subscription),
            )
            if loader_ready:
                cur.execute(
                    """
                    WITH ins AS (
                        INSERT INTO location_loader (user_id, name_of_place, sector, floar, address)
                        VALUES (%s, 'Садовод', 'А', '4', 'Корпус А')
                        ON CONFLICT (user_id) DO UPDATE SET
                            name_of_place = EXCLUDED.name_of_place,
                            sector = EXCLUDED.sector,
                            floar = EXCLUDED.floar,
                            address = EXCLUDED.address
                        RETURNING id
                    )
                    INSERT INTO location_loader_lines (location_loader_id, line)
                    SELECT id, v.line
                    FROM ins
                    CROSS JOIN (VALUES ('1'), ('4'), ('8')) AS v(line)
                    ON CONFLICT DO NOTHING
                    """,
                    (user_id,),
                )
        conn.commit()


def _login_headers(tc: TestClient, user_id: int) -> dict[str, str]:
    init_data = build_init_data(user_id=user_id, bot_token="test-bot-token-12345")
    resp = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200
    return {"X-TT-CSRF": resp.cookies.get("tt_csrf")}


def test_loader_queue_subscription_and_location_filter(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", "test-bot-token-12345")
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-service-token-12345")
    dsn = _test_dsn()

    buyer_id = 997001
    loader_ok = 997002
    loader_no_sub = 997003
    loader_expired = 997004
    _seed_user(dsn, buyer_id)
    _seed_user(dsn, loader_ok, loader_ready=True, subscription=True)
    _seed_user(dsn, loader_no_sub, loader_ready=True, subscription=False)
    _seed_user(dsn, loader_expired, loader_ready=True, subscription=True, expired=True)

    pool = DatabasePool(dsn)
    app = create_app(pool)
    with TestClient(app, base_url="https://testserver") as tc:
        h_buyer = _login_headers(tc, buyer_id)
        r_match = tc.post(
            "/api/v1/deliveries",
            headers={**h_buyer, "Idempotency-Key": f"m-{uuid.uuid4().hex}"},
            json={"description": "Коробка 1", "address_from": "Садовод линия 4", "address_to": "СДЭК"},
        )
        assert r_match.status_code == 201
        match_id = r_match.json()["id"]

        r_other = tc.post(
            "/api/v1/deliveries",
            headers={**h_buyer, "Idempotency-Key": f"o-{uuid.uuid4().hex}"},
            json={"description": "Коробка 2", "address_from": "Южные ворота", "address_to": "ПЭК"},
        )
        assert r_other.status_code == 201
        other_id = r_other.json()["id"]

        _login_headers(tc, loader_no_sub)
        r_no_sub = tc.get("/api/v1/deliveries/loader/open")
        assert r_no_sub.status_code == 403
        assert r_no_sub.json()["error"]["code"] == "subscription_required"

        _login_headers(tc, loader_expired)
        r_exp = tc.get("/api/v1/deliveries/loader/open")
        assert r_exp.status_code == 403
        assert r_exp.json()["error"]["code"] == "subscription_required"

        _login_headers(tc, loader_ok)
        r_all = tc.get("/api/v1/deliveries/loader/open")
        assert r_all.status_code == 200
        ids_all = {item["id"]: item for item in r_all.json()}
        assert ids_all[match_id]["matches_location"] is True
        assert ids_all[other_id]["matches_location"] is False

        r_filtered = tc.get("/api/v1/deliveries/loader/open?only_matching=true")
        assert r_filtered.status_code == 200
        filtered_ids = {item["id"] for item in r_filtered.json()}
        assert match_id in filtered_ids
        assert other_id not in filtered_ids


def test_loader_full_lifecycle_and_negative_transitions(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", "test-bot-token-12345")
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-service-token-12345")
    dsn = _test_dsn()

    buyer_id = 997011
    loader1 = 997012
    loader2 = 997013
    _seed_user(dsn, buyer_id)
    _seed_user(dsn, loader1, loader_ready=True, subscription=True)
    _seed_user(dsn, loader2, loader_ready=True, subscription=True)

    pool = DatabasePool(dsn)
    app = create_app(pool)
    with TestClient(app, base_url="https://testserver") as tc:
        h_buyer = _login_headers(tc, buyer_id)
        order_id = tc.post(
            "/api/v1/deliveries",
            headers={**h_buyer, "Idempotency-Key": f"c-{uuid.uuid4().hex}"},
            json={"description": "Груз", "address_from": "Садовод", "address_to": "Деловые линии"},
        ).json()["id"]

        h_l1 = _login_headers(tc, loader1)
        r_take = tc.post(
            f"/api/v1/deliveries/{order_id}/take",
            headers={**h_l1, "Idempotency-Key": f"t-{uuid.uuid4().hex}"},
        )
        assert r_take.status_code == 200

        # Завершение до начала -> 409 invalid_delivery_state
        r_early = tc.post(
            f"/api/v1/deliveries/{order_id}/complete",
            headers={**h_l1, "Idempotency-Key": f"e-{uuid.uuid4().hex}"},
            json={"photo_done": "photo_1", "comment_done": None},
        )
        assert r_early.status_code == 409
        assert r_early.json()["error"]["code"] == "invalid_delivery_state"

        # Чужой грузчик не может начать -> 403
        h_l2 = _login_headers(tc, loader2)
        r_other_start = tc.post(
            f"/api/v1/deliveries/{order_id}/start",
            headers={**h_l2, "Idempotency-Key": f"s2-{uuid.uuid4().hex}"},
        )
        assert r_other_start.status_code == 403

        # Победитель начинает и завершает
        h_l1 = _login_headers(tc, loader1)
        r_start = tc.post(
            f"/api/v1/deliveries/{order_id}/start",
            headers={**h_l1, "Idempotency-Key": f"s1-{uuid.uuid4().hex}"},
        )
        assert r_start.status_code == 200
        assert r_start.json()["order"]["status"] == "in_progress"

        comp_key = f"comp-{uuid.uuid4().hex}"
        r_comp1 = tc.post(
            f"/api/v1/deliveries/{order_id}/complete",
            headers={**h_l1, "Idempotency-Key": comp_key},
            json={"photo_done": "file_id_123", "comment_done": "Доставлено"},
        )
        assert r_comp1.status_code == 200
        assert r_comp1.json()["order"]["status"] == "done"
        assert r_comp1.json()["idempotent_replay"] is False

        # Повтор с тем же ключом -> idempotent_replay=True
        r_comp2 = tc.post(
            f"/api/v1/deliveries/{order_id}/complete",
            headers={**h_l1, "Idempotency-Key": comp_key},
            json={"photo_done": "file_id_123", "comment_done": "Доставлено"},
        )
        assert r_comp2.status_code == 200
        assert r_comp2.json()["idempotent_replay"] is True

        # История грузчика содержит завершённый заказ
        r_mine = tc.get("/api/v1/deliveries/loader/mine")
        assert r_mine.status_code == 200
        assert any(item["id"] == order_id and item["status"] == "done" for item in r_mine.json())


def test_outbox_worker_handles_started_and_completed(monkeypatch):
    sent = []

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

        def post(self, url, json=None, **kwargs):
            sent.append((url, json))
            return FakeResp()

    monkeypatch.setattr("services.worker.outbox.httpx.Client", FakeClient)
    worker = OutboxWorker(bot_token="123:ABC")

    s1, e1 = worker.deliver_event({"event_type": "delivery.started", "payload": {"order_id": 10, "buyer_id": 55}})
    s2, e2 = worker.deliver_event(
        {"event_type": "delivery.completed", "payload": {"order_id": 10, "buyer_id": 55, "photo_done": "ph1", "comment_done": "ok"}}
    )
    assert (s1, e1) == ("published", None)
    assert (s2, e2) == ("published", None)
    assert sent[0][0].endswith("/sendMessage")
    assert sent[1][0].endswith("/sendPhoto")
