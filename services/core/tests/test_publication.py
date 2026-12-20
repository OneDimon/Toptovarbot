import os

from fastapi.testclient import TestClient
import httpx
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.publication.api import (
    internal_router as publication_internal_router,
    public_router as publication_public_router,
)
from services.worker.outbox import OutboxWorker

TEST_DB_URL = os.getenv(
    "CORE_TEST_DATABASE_URL",
    "postgresql://postgres@127.0.0.1:5432/toptovar_test",
)
BOT_TOKEN = "test-bot-token-12345"
SERVICE_TOKEN = "test-service-token-12345"
SELLER_NO_SUB = 992001
SELLER_WITH_SUB = 992002


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("CORE_DATABASE_URL", TEST_DB_URL)

    pool = DatabasePool(TEST_DB_URL)
    pool.open()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM core_outbox WHERE aggregate_type = 'product'")
            cur.execute("DELETE FROM core_idempotency WHERE operation = 'publish_product'")
            cur.execute("DELETE FROM product WHERE user_id IN (%s, %s)", (SELLER_NO_SUB, SELLER_WITH_SUB))
            cur.execute("DELETE FROM core_sessions WHERE user_id IN (%s, %s)", (SELLER_NO_SUB, SELLER_WITH_SUB))
            cur.execute("DELETE FROM location WHERE user_id IN (%s, %s)", (SELLER_NO_SUB, SELLER_WITH_SUB))
            cur.execute("DELETE FROM contacts WHERE user_id IN (%s, %s)", (SELLER_NO_SUB, SELLER_WITH_SUB))
            cur.execute("DELETE FROM users WHERE user_id IN (%s, %s)", (SELLER_NO_SUB, SELLER_WITH_SUB))
            cur.execute(
                """
                INSERT INTO users (user_id, active_role, rights, subscription, offerta, tfone, organization)
                VALUES (%s, 'buyer', 'user', FALSE, TRUE, '+12025550123', 'Тестовый продавец'),
                       (%s, 'buyer', 'user', TRUE, TRUE, '+12025550124', 'Тестовый продавец')
                """,
                (SELLER_NO_SUB, SELLER_WITH_SUB),
            )
            cur.execute(
                """
                INSERT INTO location (user_id, name_of_place, sector, building, floar, line, place, address, photo)
                VALUES (%s, 'Тестовый рынок', 'А', '1', '2', '3', '4', 'Тестовая улица, 4', 'img/seller_location.jpg'),
                       (%s, 'Тестовый рынок', 'Б', '1', '2', '3', '5', 'Тестовая улица, 4', 'img/seller_location.jpg')
                """,
                (SELLER_NO_SUB, SELLER_WITH_SUB),
            )
            cur.execute(
                """
                INSERT INTO contacts (user_id, contacts_type, contacts)
                VALUES (%s, 'telegram', '@qa_seller_one'), (%s, 'telegram', '@qa_seller_two')
                """,
                (SELLER_NO_SUB, SELLER_WITH_SUB),
            )

    app = create_app(db_pool=pool)
    app.include_router(publication_public_router)
    app.include_router(publication_internal_router)
    with TestClient(app, base_url="https://testserver") as tc:
        yield tc, pool

    pool.close()


def _login_webapp(tc: TestClient, user_id: int) -> str:
    init_data = build_init_data(user_id=user_id, bot_token=BOT_TOKEN)
    resp = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200
    csrf = resp.cookies.get("tt_csrf")
    assert csrf
    return csrf


def _product_payload(**overrides):
    base = {
        "name": "Кроссовки",
        "description": "Новые, размер 42",
        "category": "Обувь",
        "category_two": "Мужская",
        "category_three": "Кроссовки",
        "price": 1250,
        "photo": "https://example.com/photo.jpg",
    }
    base.update(overrides)
    return base


def test_seller_cannot_publish_after_removing_last_contact(client):
    tc, _ = client
    csrf = _login_webapp(tc, SELLER_NO_SUB)
    contact = tc.get("/api/v1/seller/contacts").json()[0]
    deleted = tc.delete(f"/api/v1/seller/contacts/{contact['id']}", headers={"X-TT-CSRF": csrf})
    assert deleted.status_code == 204

    attempted = tc.post(
        "/api/v1/products/publish",
        json=_product_payload(),
        headers={"X-TT-CSRF": csrf, "Idempotency-Key": "pub-seller-incomplete"},
    )
    assert attempted.status_code == 403
    assert tc.get("/api/v1/products").status_code == 403


def test_cat_03_create_product_and_price_validation(client):
    tc, _ = client
    csrf = _login_webapp(tc, SELLER_NO_SUB)
    headers = {"X-TT-CSRF": csrf, "Idempotency-Key": "cat03-valid-1250"}

    resp = tc.post("/api/v1/products/publish", json=_product_payload(price=1250), headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["product"]["price"] == 1250
    assert body["product"]["publication_status"] == "queued"
    assert body["outbox_event_id"] > 0

    # Правило нуля из текущего бота: price=0 допустимо
    resp_zero = tc.post(
        "/internal/v1/products/publish",
        json=_product_payload(price=0),
        headers={
            "Authorization": f"Bearer {SERVICE_TOKEN}",
            "X-TT-Acting-User": str(SELLER_WITH_SUB),
            "Idempotency-Key": "cat03-valid-0",
        },
    )
    assert resp_zero.status_code == 200
    assert resp_zero.json()["product"]["price"] == 0

    # Текст или отрицательная цена -> 422
    for bad_price in ("abc", -10):
        bad_resp = tc.post(
            "/api/v1/products/publish",
            json=_product_payload(price=bad_price),
            headers={"X-TT-CSRF": csrf, "Idempotency-Key": f"cat03-bad-{bad_price}"},
        )
        assert bad_resp.status_code == 422


def test_cat_04_daily_limit_without_and_with_subscription(client):
    tc, _ = client
    csrf_no_sub = _login_webapp(tc, SELLER_NO_SUB)

    first = tc.post(
        "/api/v1/products/publish",
        json=_product_payload(name="Товар 1"),
        headers={"X-TT-CSRF": csrf_no_sub, "Idempotency-Key": "cat04-nosub-1"},
    )
    assert first.status_code == 200

    second = tc.post(
        "/api/v1/products/publish",
        json=_product_payload(name="Товар 2"),
        headers={"X-TT-CSRF": csrf_no_sub, "Idempotency-Key": "cat04-nosub-2"},
    )
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "daily_limit_exceeded"

    # С подпиской можно публиковать несколько товаров в день
    for idx in (1, 2):
        sub_resp = tc.post(
            "/internal/v1/products/publish",
            json=_product_payload(name=f"Подписка {idx}"),
            headers={
                "Authorization": f"Bearer {SERVICE_TOKEN}",
                "X-TT-Acting-User": str(SELLER_WITH_SUB),
                "Idempotency-Key": f"cat04-sub-{idx}",
            },
        )
        assert sub_resp.status_code == 200


def test_cat_05_outbox_idempotency_and_delivery_statuses(client, monkeypatch):
    tc, pool = client
    csrf = _login_webapp(tc, SELLER_NO_SUB)
    idem_key = "cat05-idem-1"
    payload = _product_payload(name="Идемпотентный товар")

    first = tc.post(
        "/api/v1/products/publish",
        json=payload,
        headers={"X-TT-CSRF": csrf, "Idempotency-Key": idem_key},
    )
    assert first.status_code == 200
    assert first.json()["idempotent_replay"] is False
    product_id = first.json()["product"]["id"]
    outbox_id = first.json()["outbox_event_id"]

    replay = tc.post(
        "/api/v1/products/publish",
        json=payload,
        headers={"X-TT-CSRF": csrf, "Idempotency-Key": idem_key},
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["product"]["id"] == product_id
    assert replay.json()["outbox_event_id"] == outbox_id

    conflict = tc.post(
        "/api/v1/products/publish",
        json=_product_payload(name="Другой товар"),
        headers={"X-TT-CSRF": csrf, "Idempotency-Key": idem_key},
    )
    assert conflict.status_code == 409

    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM product WHERE user_id = %s", (SELLER_NO_SUB,))
            assert cur.fetchone()["cnt"] == 1
            cur.execute(
                "SELECT COUNT(*) AS cnt FROM core_outbox WHERE aggregate_type = 'product' AND aggregate_id = %s",
                (str(product_id),),
            )
            assert cur.fetchone()["cnt"] == 1

    # Worker: пустой CHANNEL -> failed без падения
    worker_no_channel = OutboxWorker(
        core_base_url="https://testserver",
        service_token=SERVICE_TOKEN,
        bot_token=BOT_TOKEN,
        channel="",
    )
    status, err = worker_no_channel.deliver_event(
        {"id": outbox_id, "event_type": "product.published", "payload": payload}
    )
    assert status == "failed"
    assert err

    # Worker: бот не админ в канале (Telegram 403) -> failed без падения
    class _FakeForbiddenResp:
        status_code = 403
        text = "Forbidden: bot is not an administrator"

        def json(self):
            return {"ok": False, "description": "Forbidden: bot is not an administrator"}

    from unittest.mock import patch
    with patch.object(httpx.Client, "post", lambda *args, **kwargs: _FakeForbiddenResp()):
        worker_forbidden = OutboxWorker(
            core_base_url="https://testserver",
            service_token=SERVICE_TOKEN,
            bot_token=BOT_TOKEN,
            channel="@test_channel",
        )
        status2, err2 = worker_forbidden.deliver_event(
            {"id": outbox_id, "event_type": "product.published", "payload": payload}
        )
    assert status2 == "failed"
    assert "not an administrator" in (err2 or "")

    # Claim + report failed -> статус товара становится failed
    claim = tc.post(
        "/internal/v1/outbox/claim",
        json={"limit": 100},
        headers={"Authorization": f"Bearer {SERVICE_TOKEN}"},
    )
    assert claim.status_code == 200
    assert any(ev["id"] == outbox_id for ev in claim.json()["events"])

    res_fail = tc.post(
        f"/internal/v1/outbox/{outbox_id}/result",
        json={"status": "failed", "error": err2},
        headers={"Authorization": f"Bearer {SERVICE_TOKEN}"},
    )
    assert res_fail.status_code == 200

    prod_after_fail = tc.get(f"/api/v1/products/{product_id}")
    assert prod_after_fail.status_code == 200
    assert prod_after_fail.json()["publication_status"] == "failed"
    assert prod_after_fail.json()["delivery_error"] == err2

    # Report published -> статус товара становится published
    res_ok = tc.post(
        f"/internal/v1/outbox/{outbox_id}/result",
        json={"status": "published"},
        headers={"Authorization": f"Bearer {SERVICE_TOKEN}"},
    )
    assert res_ok.status_code == 200
    prod_after_ok = tc.get(f"/api/v1/products/{product_id}")
    assert prod_after_ok.status_code == 200
    assert prod_after_ok.json()["publication_status"] == "published"
    assert prod_after_ok.json()["published_at"] is not None


def test_tov035_worker_delivers_uploaded_product_photo_via_sendphoto():
    """TOV-035: OutboxWorker fetches /api/v1/products/{id}/photo and posts multipart sendPhoto."""
    from unittest.mock import patch
    import json

    class _FakeResp:
        def __init__(self, status_code, *, content=b"", headers=None, json_data=None, text=""):
            self.status_code = status_code
            self.content = content
            self.headers = headers or {}
            self._json_data = json_data
            self.text = text

        def json(self):
            return self._json_data if self._json_data is not None else {}

    def _run_case(content_type: str, photo_status: int = 200, body: bytes = b"\x89PNG\r\n\x1a\n"):
        calls = {"get": [], "post": []}

        def _fake_get(self, url, *args, **kwargs):
            calls["get"].append(url)
            return _FakeResp(
                photo_status,
                content=body if photo_status == 200 else b"",
                headers={"content-type": content_type},
            )

        def _fake_post(self, url, *args, **kwargs):
            calls["post"].append((url, kwargs))
            return _FakeResp(200, json_data={"ok": True, "result": {"message_id": 1}})

        worker = OutboxWorker(
            core_base_url="http://127.0.0.1:8100",
            service_token=SERVICE_TOKEN,
            bot_token=BOT_TOKEN,
            channel="@testovarov",
            link_bot="https://t.me/BotTovarks_bot",
        )
        event = {
            "id": 7,
            "event_type": "product.published",
            "payload": {
                "product_id": 241,
                "name": "Тестовый товар",
                "description": "Описание",
                "price": 30000,
                "photo": "/api/v1/products/photos/11111111-2222-3333-4444-555555555555",
            },
        }
        with patch.object(httpx.Client, "get", _fake_get), patch.object(
            httpx.Client, "post", _fake_post
        ):
            res = worker.deliver_event(event)
        return res, calls

    # POS: PNG photo fetched and sent via multipart sendPhoto with reply_markup
    (status, err), calls = _run_case("image/png; charset=binary")
    assert (status, err) == ("published", None)
    assert calls["get"] == ["http://127.0.0.1:8100/api/v1/products/241/photo"]
    assert len(calls["post"]) == 1
    post_url, post_kwargs = calls["post"][0]
    assert post_url.endswith("/sendPhoto")
    assert post_kwargs["files"]["photo"][0] == "product.png"
    assert post_kwargs["files"]["photo"][2] == "image/png"
    markup = json.loads(post_kwargs["data"]["reply_markup"])
    assert markup["inline_keyboard"][0][0]["url"] == "https://t.me/BotTovarks_bot"

    # BND: WebP and JPEG extensions
    (status_w, _), calls_w = _run_case("image/webp")
    assert status_w == "published"
    assert calls_w["post"][0][1]["files"]["photo"][0] == "product.webp"
    (status_j, _), calls_j = _run_case("image/jpeg")
    assert status_j == "published"
    assert calls_j["post"][0][1]["files"]["photo"][0] == "product.jpg"

    # NEG: missing photo (404) fails without sending text-only message
    (status_404, err_404), calls_404 = _run_case("image/png", photo_status=404)
    assert status_404 == "failed"
    assert "404" in (err_404 or "")
    assert calls_404["post"] == []
