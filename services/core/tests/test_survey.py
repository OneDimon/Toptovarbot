import io
from uuid import uuid4
import os

from fastapi.testclient import TestClient
from PIL import Image
import psycopg
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations
from core.survey.api import (
    internal_router as survey_internal_router,
    public_router as survey_public_router,
)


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
    apply_migrations(_test_dsn())


@pytest.fixture(autouse=True)
def clean_tables() -> None:
    with psycopg.connect(_test_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM core_survey_responses")
            cur.execute("DELETE FROM core_survey_assignments")
            cur.execute("DELETE FROM core_surveys")
            cur.execute("DELETE FROM core_outbox WHERE aggregate_type = 'survey'")
            cur.execute("DELETE FROM core_media WHERE starts_with(storage_key, 'survey/')")
        conn.commit()


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch, tmp_path) -> TestClient:
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-service-token")
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-03T10:00:00+00:00")
    monkeypatch.setenv("CORE_MEDIA_DIR", str(tmp_path / "media"))
    pool = DatabasePool(_test_dsn())
    app = create_app(pool)
    app.include_router(survey_public_router)
    app.include_router(survey_internal_router)
    with TestClient(app, base_url="https://testserver") as c:
        yield c


HEADERS = {"Authorization": "Bearer test-service-token"}
BOT_TOKEN = "test-survey-bot-token"


def _login_buyer(client: TestClient, buyer_id: int = 990000000101, city: str | None = "Москва") -> str:
    with psycopg.connect(_test_dsn()) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, city, tfone, offerta, active_role, rights)
            VALUES (%s, %s, '+12025550123', TRUE, 'loader', 'user')
            ON CONFLICT (user_id) DO UPDATE SET city = EXCLUDED.city,
                tfone = EXCLUDED.tfone, offerta = EXCLUDED.offerta
            """,
            (buyer_id, city),
        )
    resp = client.post("/api/v1/auth/telegram-webapp", json={
        "init_data": build_init_data(user_id=buyer_id, bot_token=BOT_TOKEN),
    })
    assert resp.status_code == 200
    return resp.cookies["tt_csrf"]


def _upload_survey_photo(client: TestClient, headers: dict[str, str]) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(80, 140, 220)).save(buf, format="JPEG")
    resp = client.post(
        "/api/v1/surveys/photos",
        files={"file": ("survey.jpg", buf.getvalue(), "image/jpeg")},
        headers=headers,
    )
    assert resp.status_code == 201
    return resp.json()["photo_url"]


def test_role_settings_gate_survey_without_switching_active_role(client: TestClient) -> None:
    csrf = _login_buyer(client, buyer_id=990000000105, city=None)
    headers = {"X-TT-CSRF": csrf}
    payload = {
        "product_name": "Test product",
        "photo_url": f"/api/v1/surveys/photos/{uuid4()}",
        "status": "draft",
    }
    assert client.post("/api/v1/surveys", json=payload, headers=headers).status_code == 403
    assert client.get("/api/v1/surveys/seller/requests").status_code == 403
    assert client.patch("/api/v1/me/city", json={"city": "Казань"}, headers=headers).status_code == 200

    photo_url = _upload_survey_photo(client, headers)
    created = client.post("/api/v1/surveys", json={**payload, "photo_url": photo_url}, headers=headers)
    assert created.status_code == 200
    result_url = f"/api/v1/surveys/by-hash/{created.json()['result_hash']}"
    assert client.get(result_url).status_code == 200
    assert client.get("/api/v1/surveys/seller/requests").status_code == 403

    _login_buyer(client, buyer_id=990000000106)
    assert client.get(result_url).status_code == 403


def test_ready_buyer_can_start_survey_using_catalog_sellers(client: TestClient) -> None:
    buyer_id, seller_id = 990000000107, 990000000108
    csrf = _login_buyer(client, buyer_id=buyer_id)
    category_name = f'Опрос QA {uuid4().hex}'
    category_root = category_name
    with psycopg.connect(_test_dsn()) as conn:
        category = conn.execute(
            """
            INSERT INTO categories_product (category_one, category_two, category_three)
            VALUES (%s, 'Опрос', %s)
            ON CONFLICT (category_three) DO UPDATE SET category_two = EXCLUDED.category_two
            RETURNING id
            """,
            (category_root, category_name),
        ).fetchone()
        assert category is not None
        conn.execute("INSERT INTO users (user_id) VALUES (%s) ON CONFLICT DO NOTHING", (seller_id,))
        conn.execute("DELETE FROM product WHERE user_id IN (%s, %s)", (buyer_id, seller_id))
        conn.execute(
            "INSERT INTO product (user_id, name, category_three) VALUES (%s, 'Товар', %s), (%s, 'Товар', %s)",
            (buyer_id, category_name, seller_id, category_name),
        )

    headers = {"X-TT-CSRF": csrf}
    photo_url = _upload_survey_photo(client, headers)
    response = client.post("/api/v1/surveys", headers=headers, json={
        "product_name": "Товар из справочника",
        "category_id": category[0],
        "photo_url": photo_url,
        "status": "active",
    })
    assert response.status_code == 200
    assert response.json()["assigned_sellers_count"] == 1
    seller_requests = client.get(f"/internal/v1/surveys/seller/{seller_id}/requests", headers=HEADERS)
    assert seller_requests.json()[0]["survey_id"] == response.json()["id"]


def test_create_survey_draft_cancel_and_deduplication(client: TestClient) -> None:
    draft_res = client.post(
        "/internal/v1/surveys",
        headers=HEADERS,
        json={
            "buyer_id": 990000000101,
            "category_id": 10,
            "product_name": "iPhone 15",
            "photo_url": "https://example.com/iphone15.jpg",
            "status": "draft",
        },
    )
    assert draft_res.status_code == 200
    draft = draft_res.json()
    assert draft["status"] == "draft"
    assert draft["photo_url"] == "https://example.com/iphone15.jpg"

    cancel_res = client.post(
        f"/internal/v1/surveys/{draft['id']}/cancel",
        headers=HEADERS,
        params={"buyer_id": 990000000101},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    first = client.post(
        "/internal/v1/surveys",
        headers=HEADERS,
        json={
            "buyer_id": 990000000101,
            "category_id": 10,
            "product_name": "iPhone 15",
            "photo_url": "https://example.com/iphone15.jpg",
            "status": "active",
            "seller_ids": [990000000201, 990000000201, 990000000202],
        },
    )
    assert first.status_code == 200
    first_data = first.json()
    assert first_data["assigned_sellers_count"] == 2

    second = client.post(
        "/internal/v1/surveys",
        headers=HEADERS,
        json={
            "buyer_id": 990000000101,
            "category_id": 10,
            "product_name": "iPhone 15",
            "photo_url": "https://example.com/iphone15.jpg",
            "status": "active",
            "seller_ids": [990000000201, 990000000202],
        },
    )
    assert second.status_code == 200
    assert second.json()["id"] == first_data["id"]
    assert second.json()["assigned_sellers_count"] == 2


def test_seller_four_response_types_and_forbidden_for_other_seller(
    client: TestClient,
) -> None:
    survey = client.post(
        "/internal/v1/surveys",
        headers=HEADERS,
        json={
            "buyer_id": 990000000101,
            "category_id": 20,
            "product_name": "MacBook Air",
            "photo_url": "https://example.com/macbook.jpg",
            "status": "active",
            "seller_ids": [
                990000000201,
                990000000202,
                990000000203,
                990000000204,
            ],
        },
    ).json()

    def _assignment_id(seller_id: int) -> int:
        reqs = client.get(
            f"/internal/v1/surveys/seller/{seller_id}/requests",
            headers=HEADERS,
        ).json()
        return reqs[0]["assignment_id"]

    a1 = _assignment_id(990000000201)
    a2 = _assignment_id(990000000202)
    a3 = _assignment_id(990000000203)
    a4 = _assignment_id(990000000204)

    # Чужой продавец -> 403 forbidden
    forbidden = client.post(
        f"/internal/v1/surveys/assignments/{a1}/respond",
        headers=HEADERS,
        json={"seller_id": 990000000999, "response_type": "out_of_stock"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"

    # 1. Есть (цена, количество, фото)
    r1 = client.post(
        f"/internal/v1/surveys/assignments/{a1}/respond",
        headers=HEADERS,
        json={
            "seller_id": 990000000201,
            "response_type": "in_stock",
            "price": 120000,
            "quantity": 3,
            "photo_url": "https://example.com/mac.jpg",
        },
    )
    assert r1.status_code == 200

    # 2. Нет
    r2 = client.post(
        f"/internal/v1/surveys/assignments/{a2}/respond",
        headers=HEADERS,
        json={"seller_id": 990000000202, "response_type": "out_of_stock"},
    )
    assert r2.status_code == 200

    # 3. Похожий товар (несколько аналогов)
    r3 = client.post(
        f"/internal/v1/surveys/assignments/{a3}/respond",
        headers=HEADERS,
        json={
            "seller_id": 990000000203,
            "response_type": "similar",
            "analogs": [
                {"name": "MacBook Pro 14", "price": 150000},
                {"name": "ASUS Zenbook", "price": 95000},
            ],
        },
    )
    assert r3.status_code == 200
    assert len(r3.json()["analogs"]) == 2

    # 4. Ожидаю (1/3/5/7 дней)
    bad_wait = client.post(
        f"/internal/v1/surveys/assignments/{a4}/respond",
        headers=HEADERS,
        json={"seller_id": 990000000204, "response_type": "waiting", "wait_days": 2},
    )
    assert bad_wait.status_code == 422

    r4 = client.post(
        f"/internal/v1/surveys/assignments/{a4}/respond",
        headers=HEADERS,
        json={"seller_id": 990000000204, "response_type": "waiting", "wait_days": 5},
    )
    assert r4.status_code == 200

    # Совместимость /catalog/?hash=...
    _login_buyer(client)
    by_hash = client.get(f"/api/v1/surveys/by-hash/{survey['result_hash']}")
    assert by_hash.status_code == 200
    data = by_hash.json()
    assert data["answered_count"] == 4
    assert data["total_assignments"] == 4


def test_outbox_15m_intermediate_and_30m_final_with_fake_now(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    survey = client.post(
        "/internal/v1/surveys",
        headers=HEADERS,
        json={
            "buyer_id": 990000000101,
            "category_id": 30,
            "product_name": "AirPods Pro",
            "photo_url": "https://example.com/airpods.jpg",
            "status": "active",
            "seller_ids": [990000000201],
        },
    ).json()

    # На 10:00 ничего не должно сработать
    p0 = client.post("/internal/v1/surveys/outbox/process", headers=HEADERS).json()
    assert p0["processed_count"] == 0

    # +15 минут -> промежуточный результат
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-03T10:15:00+00:00")
    p15 = client.post("/internal/v1/surveys/outbox/process", headers=HEADERS).json()
    assert p15["processed_count"] == 1
    assert p15["events"][0]["event_type"] == "survey.intermediate_results"

    # +30 минут -> итоговый результат
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-03T10:30:00+00:00")
    p30 = client.post("/internal/v1/surveys/outbox/process", headers=HEADERS).json()
    assert p30["processed_count"] == 1
    assert p30["events"][0]["event_type"] == "survey.final_results"

    _login_buyer(client)
    res = client.get(f"/api/v1/surveys/by-hash/{survey['result_hash']}").json()
    assert res["survey"]["status"] == "completed"
    assert res["survey"]["intermediate_notified_at"] is not None
    assert res["survey"]["final_notified_at"] is not None


def test_tov035_survey_ttl_notifications_seller_photo_and_bot_push(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx
    from psycopg.rows import dict_row
    from services.worker.outbox import OutboxWorker

    buyer_id = 990000000301
    seller_id = 990000000302

    def _login_ready_seller() -> str:
        with psycopg.connect(_test_dsn()) as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, city, tfone, offerta, organization, active_role, rights)
                VALUES (%s, 'Москва', '+12025550123', TRUE, 'Тест Опт', 'seller', 'user')
                ON CONFLICT (user_id) DO UPDATE SET
                    city = EXCLUDED.city,
                    tfone = EXCLUDED.tfone,
                    offerta = EXCLUDED.offerta,
                    organization = EXCLUDED.organization
                """,
                (seller_id,),
            )
            if conn.execute("SELECT 1 FROM location WHERE user_id = %s LIMIT 1", (seller_id,)).fetchone() is None:
                conn.execute(
                    """
                    INSERT INTO location (user_id, name_of_place, address, photo)
                    VALUES (%s, 'ТЦ Тест', 'ул. Тестовая, 1', 'https://example.com/loc.jpg')
                    """,
                    (seller_id,),
                )
            if conn.execute("SELECT 1 FROM contacts WHERE user_id = %s LIMIT 1", (seller_id,)).fetchone() is None:
                conn.execute(
                    """
                    INSERT INTO contacts (user_id, contacts_type, contacts)
                    VALUES (%s, 'telegram', '@test_seller_tov035')
                    """,
                    (seller_id,),
                )
        resp = client.post(
            "/api/v1/auth/telegram-webapp",
            json={"init_data": build_init_data(user_id=seller_id, bot_token=BOT_TOKEN)},
        )
        assert resp.status_code == 200
        return resp.cookies["tt_csrf"]

    with psycopg.connect(_test_dsn()) as conn:
        conn.execute("DELETE FROM user_notifications WHERE user_id = %s", (seller_id,))

    buyer_csrf = _login_buyer(client, buyer_id=buyer_id)
    buyer_headers = {"X-TT-CSRF": buyer_csrf}
    buyer_photo_url = _upload_survey_photo(client, buyer_headers)

    # POS: создание активного опроса создаёт уведомление и событие survey.seller_assigned
    created = client.post(
        "/api/v1/surveys",
        headers=buyer_headers,
        json={
            "product_name": "Товар TOV-035 #1",
            "category_name": "Электроника",
            "photo_url": buyer_photo_url,
            "status": "active",
            "seller_ids": [seller_id],
        },
    )
    assert created.status_code == 200
    survey1 = created.json()

    with psycopg.connect(_test_dsn(), row_factory=dict_row) as conn:
        notif_rows = conn.execute(
            """
            SELECT category, action_url, payload
            FROM user_notifications
            WHERE user_id = %s
            ORDER BY id DESC
            """,
            (seller_id,),
        ).fetchall()
        assert len(notif_rows) == 1
        assert notif_rows[0]["category"] == "survey"
        assert notif_rows[0]["action_url"] == "/seller/requests"
        assert notif_rows[0]["payload"]["survey_id"] == survey1["id"]

        outbox_rows = conn.execute(
            """
            SELECT event_type, payload
            FROM core_outbox
            WHERE aggregate_type = 'survey'
              AND aggregate_id = %s
              AND event_type = 'survey.seller_assigned'
            """,
            (str(survey1["id"]),),
        ).fetchall()
        assert len(outbox_rows) == 1
        assert outbox_rows[0]["payload"]["seller_id"] == seller_id

    seller_csrf = _login_ready_seller()
    seller_headers = {"X-TT-CSRF": seller_csrf}

    count_resp = client.get("/api/v1/surveys/seller/requests/count")
    assert count_resp.status_code == 200
    assert count_resp.json() == {"pending_count": 1}

    reqs_resp = client.get("/api/v1/surveys/seller/requests", params={"status": "pending"})
    assert reqs_resp.status_code == 200
    reqs = reqs_resp.json()
    assert len(reqs) == 1
    assert reqs[0]["is_expired"] is False
    assert reqs[0]["remaining_seconds"] > 0
    assignment1_id = reqs[0]["assignment_id"]

    # POS: продавец загружает фото и отвечает в пределах 30 минут
    seller_photo_url = _upload_survey_photo(client, seller_headers)
    respond_ok = client.post(
        f"/api/v1/surveys/assignments/{assignment1_id}/respond",
        headers=seller_headers,
        json={
            "response_type": "in_stock",
            "price": 1500,
            "quantity": 4,
            "photo_url": seller_photo_url,
        },
    )
    assert respond_ok.status_code == 200

    count_after = client.get("/api/v1/surveys/seller/requests/count")
    assert count_after.status_code == 200
    assert count_after.json() == {"pending_count": 0}

    buyer_csrf = _login_buyer(client, buyer_id=buyer_id)
    buyer_headers = {"X-TT-CSRF": buyer_csrf}
    buyer_read_seller_photo = client.get(seller_photo_url)
    assert buyer_read_seller_photo.status_code == 200

    # NEG / BND: через 31 минуту новый опрос считается просроченным -> 410 survey_expired
    created2 = client.post(
        "/api/v1/surveys",
        headers=buyer_headers,
        json={
            "product_name": "Товар TOV-035 #2",
            "photo_url": buyer_photo_url,
            "status": "active",
            "seller_ids": [seller_id],
        },
    )
    assert created2.status_code == 200

    seller_csrf = _login_ready_seller()
    seller_headers = {"X-TT-CSRF": seller_csrf}
    pending_before_exp = client.get("/api/v1/surveys/seller/requests", params={"status": "pending"}).json()
    assert len(pending_before_exp) == 1
    assignment2_id = pending_before_exp[0]["assignment_id"]

    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-03T10:31:00+00:00")
    assert client.get("/api/v1/surveys/seller/requests/count").json() == {"pending_count": 0}
    assert client.get("/api/v1/surveys/seller/requests", params={"status": "pending"}).json() == []

    respond_expired = client.post(
        f"/api/v1/surveys/assignments/{assignment2_id}/respond",
        headers=seller_headers,
        json={"response_type": "out_of_stock"},
    )
    assert respond_expired.status_code == 410
    assert respond_expired.json()["error"]["code"] == "survey_expired"

    # POS (worker): доставка survey.seller_assigned в Telegram
    sent_calls: list[dict] = []

    class FakeResponse:
        status_code = 200

        def json(self) -> dict:
            return {"ok": True}

    def fake_post(self_client, url, *, json=None, **kwargs):
        sent_calls.append({"url": url, "json": json})
        return FakeResponse()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setenv("MINIAPP_URL", "https://toptovar.example")

    worker = OutboxWorker(bot_token="123456:test-bot-token")
    status, error = worker.deliver_event(
        {
            "event_type": "survey.seller_assigned",
            "payload": {
                "survey_id": survey1["id"],
                "seller_id": seller_id,
                "product_name": "Товар TOV-035 #1",
                "category_name": "Электроника",
            },
        }
    )
    assert (status, error) == ("published", None)
    assert len(sent_calls) == 1
    assert sent_calls[0]["url"].endswith("/sendMessage")
    assert sent_calls[0]["json"]["chat_id"] == seller_id
    assert "30 минут" in sent_calls[0]["json"]["text"]
    assert "Товар TOV-035 #1" in sent_calls[0]["json"]["text"]
    assert "Электроника" in sent_calls[0]["json"]["text"]
    assert sent_calls[0]["json"]["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"] == (
        "https://toptovar.example/seller/requests"
    )


def test_tov035_buyer_survey_history_and_isolation(client: TestClient) -> None:
    buyer_id = 990000000401
    other_buyer_id = 990000000402
    seller_id = 990000000403

    with psycopg.connect(_test_dsn()) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, city, tfone, offerta, organization, active_role, rights)
            VALUES (%s, 'Москва', '+12025550123', TRUE, 'Тест Опт', 'seller', 'user')
            ON CONFLICT (user_id) DO UPDATE SET
                city = EXCLUDED.city,
                tfone = EXCLUDED.tfone,
                offerta = EXCLUDED.offerta,
                organization = EXCLUDED.organization
            """,
            (seller_id,),
        )
        if conn.execute("SELECT 1 FROM location WHERE user_id = %s LIMIT 1", (seller_id,)).fetchone() is None:
            conn.execute(
                """
                INSERT INTO location (user_id, name_of_place, address, photo)
                VALUES (%s, 'ТЦ Тест', 'ул. Тестовая, 1', 'https://example.com/loc.jpg')
                """,
                (seller_id,),
            )
        if conn.execute("SELECT 1 FROM contacts WHERE user_id = %s LIMIT 1", (seller_id,)).fetchone() is None:
            conn.execute(
                """
                INSERT INTO contacts (user_id, contacts_type, contacts)
                VALUES (%s, 'telegram', '@test_seller_history')
                """,
                (seller_id,),
            )

    buyer_csrf = _login_buyer(client, buyer_id=buyer_id)
    buyer_headers = {"X-TT-CSRF": buyer_csrf}
    photo_url = _upload_survey_photo(client, buyer_headers)

    active_resp = client.post(
        "/api/v1/surveys",
        headers=buyer_headers,
        json={
            "product_name": "Товар история Active",
            "category_name": "Обувь",
            "photo_url": photo_url,
            "status": "active",
            "seller_ids": [seller_id],
        },
    )
    assert active_resp.status_code == 200
    active_survey = active_resp.json()

    draft_resp = client.post(
        "/api/v1/surveys",
        headers=buyer_headers,
        json={
            "product_name": "Товар история Draft",
            "category_name": "Обувь",
            "photo_url": photo_url,
            "status": "draft",
        },
    )
    assert draft_resp.status_code == 200
    draft_survey = draft_resp.json()

    # Продавец отвечает на active-опрос
    seller_login = client.post(
        "/api/v1/auth/telegram-webapp",
        json={"init_data": build_init_data(user_id=seller_id, bot_token=BOT_TOKEN)},
    )
    assert seller_login.status_code == 200
    seller_headers = {"X-TT-CSRF": seller_login.cookies["tt_csrf"]}
    reqs = client.get("/api/v1/surveys/seller/requests", params={"status": "pending"}).json()
    assert len(reqs) == 1
    respond = client.post(
        f"/api/v1/surveys/assignments/{reqs[0]['assignment_id']}/respond",
        headers=seller_headers,
        json={"response_type": "out_of_stock"},
    )
    assert respond.status_code == 200

    # POS: покупатель видит оба опроса, у active 1/1, у draft 0/0
    _login_buyer(client, buyer_id=buyer_id)
    history_all = client.get("/api/v1/surveys/my")
    assert history_all.status_code == 200
    data_all = history_all.json()
    assert data_all["total"] == 2
    assert len(data_all["items"]) == 2
    by_id = {item["id"]: item for item in data_all["items"]}
    assert by_id[active_survey["id"]]["assigned_sellers_count"] == 1
    assert by_id[active_survey["id"]]["answered_count"] == 1
    assert by_id[active_survey["id"]]["is_expired"] is False
    assert by_id[active_survey["id"]]["expires_at"] is not None
    assert by_id[draft_survey["id"]]["assigned_sellers_count"] == 0
    assert by_id[draft_survey["id"]]["answered_count"] == 0

    # POS: фильтр status=active возвращает только активный (total=1)
    history_active = client.get("/api/v1/surveys/my", params={"status": "active"})
    assert history_active.status_code == 200
    data_active = history_active.json()
    assert data_active["total"] == 1
    assert len(data_active["items"]) == 1
    assert data_active["items"][0]["id"] == active_survey["id"]

    # SEC: другой покупатель не видит чужие опросы
    _login_buyer(client, buyer_id=other_buyer_id)
    history_other = client.get("/api/v1/surveys/my")
    assert history_other.status_code == 200
    assert history_other.json() == {"total": 0, "items": []}


def test_tov035_survey_completion_notifications_and_enriched_results(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx
    from psycopg.rows import dict_row
    from services.worker.outbox import OutboxWorker

    buyer_id = 990000000501
    seller_id = 990000000502

    with psycopg.connect(_test_dsn()) as conn:
        conn.execute("DELETE FROM user_notifications WHERE user_id IN (%s, %s)", (buyer_id, seller_id))
        conn.execute("DELETE FROM location WHERE user_id = %s", (seller_id,))
        conn.execute(
            """
            INSERT INTO users (user_id, city, tfone, offerta, organization, active_role, rights)
            VALUES (%s, 'Москва', '+12025550123', TRUE, 'ООО Обогащённый Опт', 'seller', 'user')
            ON CONFLICT (user_id) DO UPDATE SET
                city = EXCLUDED.city,
                tfone = EXCLUDED.tfone,
                offerta = EXCLUDED.offerta,
                organization = EXCLUDED.organization
            """,
            (seller_id,),
        )
        conn.execute(
            """
            INSERT INTO location (user_id, name_of_place, address, photo)
            VALUES (%s, 'ТЦ Садовод', 'Линия 10, пав. 42', 'https://example.com/loc-sadovod.jpg')
            """,
            (seller_id,),
        )

    buyer_csrf = _login_buyer(client, buyer_id=buyer_id)
    buyer_headers = {"X-TT-CSRF": buyer_csrf}
    photo_url = _upload_survey_photo(client, buyer_headers)

    created = client.post(
        "/api/v1/surveys",
        headers=buyer_headers,
        json={
            "product_name": "Товар Уведомления TOV-035",
            "category_name": "Одежда",
            "photo_url": photo_url,
            "status": "active",
            "seller_ids": [seller_id],
        },
    )
    assert created.status_code == 200
    survey = created.json()
    survey_id = survey["id"]

    # Продавец отвечает на запрос
    seller_login = client.post(
        "/api/v1/auth/telegram-webapp",
        json={"init_data": build_init_data(user_id=seller_id, bot_token=BOT_TOKEN)},
    )
    assert seller_login.status_code == 200
    seller_headers = {"X-TT-CSRF": seller_login.cookies["tt_csrf"]}
    reqs = client.get("/api/v1/surveys/seller/requests", params={"status": "pending"}).json()
    assert len(reqs) == 1
    respond = client.post(
        f"/api/v1/surveys/assignments/{reqs[0]['assignment_id']}/respond",
        headers=seller_headers,
        json={
            "response_type": "in_stock",
            "price": 2500,
            "quantity": 10,
        },
    )
    assert respond.status_code == 200

    # POS: +15m -> промежуточные результаты + уведомление покупателю
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-03T10:15:00+00:00")
    p15 = client.post("/internal/v1/surveys/outbox/process", headers=HEADERS)
    assert p15.status_code == 200
    p15_data = p15.json()
    assert p15_data["processed_count"] == 1
    ev15 = p15_data["events"][0]
    assert ev15["event_type"] == "survey.intermediate_results"
    assert ev15["buyer_id"] == buyer_id
    assert ev15["answered_count"] == 1
    assert ev15["total_assignments"] == 1

    # POS: +30m -> итоговые результаты + уведомление покупателю
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-03T10:30:00+00:00")
    p30 = client.post("/internal/v1/surveys/outbox/process", headers=HEADERS)
    assert p30.status_code == 200
    p30_data = p30.json()
    assert p30_data["processed_count"] == 1
    ev30 = p30_data["events"][0]
    assert ev30["event_type"] == "survey.final_results"
    assert ev30["buyer_id"] == buyer_id
    assert ev30["answered_count"] == 1
    assert ev30["total_assignments"] == 1

    with psycopg.connect(_test_dsn(), row_factory=dict_row) as conn:
        notifs = conn.execute(
            """
            SELECT category, severity, title, body, action_url, payload
            FROM user_notifications
            WHERE user_id = %s
            ORDER BY id ASC
            """,
            (buyer_id,),
        ).fetchall()
        assert len(notifs) == 2
        assert notifs[0]["title"] == "Промежуточные результаты опроса"
        assert notifs[0]["action_url"] == f"/surveys/{survey_id}/results"
        assert notifs[1]["title"] == "Онлайн-опрос завершён"
        assert notifs[1]["action_url"] == f"/surveys/{survey_id}/results"

    # POS: GET /api/v1/surveys/{id}/results содержит seller_organization и seller_market
    _login_buyer(client, buyer_id=buyer_id)
    results_resp = client.get(f"/api/v1/surveys/{survey_id}/results")
    assert results_resp.status_code == 200
    results_data = results_resp.json()
    assert len(results_data["responses"]) == 1
    seller_item = results_data["responses"][0]
    assert seller_item["seller_organization"] == "ООО Обогащённый Опт"
    assert seller_item["seller_market"] == "ТЦ Садовод"
    assert seller_item["seller_address"] == "Линия 10, пав. 42"

    # POS (worker): OutboxWorker._process_survey_outbox отправляет sendMessage покупателю
    sent_calls: list[dict] = []

    class FakeResponse:
        status_code = 200

        def __init__(self, payload: dict) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._payload

    def fake_post(self_client, url, *, json=None, **kwargs):
        if url.endswith("/internal/v1/surveys/outbox/process"):
            return FakeResponse(p30_data)
        sent_calls.append({"url": url, "json": json})
        return FakeResponse({"ok": True})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    monkeypatch.setenv("MINIAPP_URL", "https://toptovar.example")

    worker = OutboxWorker(bot_token="123456:test-bot-token")
    processed = worker._process_survey_outbox()
    assert processed == 1
    assert len(sent_calls) == 1
    assert sent_calls[0]["url"].endswith("/sendMessage")
    assert sent_calls[0]["json"]["chat_id"] == buyer_id
    assert "Онлайн-опрос завершён" in sent_calls[0]["json"]["text"]
    assert sent_calls[0]["json"]["reply_markup"]["inline_keyboard"][0][0]["web_app"]["url"] == (
        f"https://toptovar.example/surveys/{survey_id}/results"
    )
