import os

from fastapi.testclient import TestClient
import psycopg
import pytest

from core.app import create_app
from core.db import DatabasePool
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
        conn.commit()


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("CORE_SERVICE_TOKEN", "test-service-token")
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-03T10:00:00+00:00")
    pool = DatabasePool(_test_dsn())
    app = create_app(pool)
    app.include_router(survey_public_router)
    app.include_router(survey_internal_router)
    with TestClient(app) as c:
        yield c


HEADERS = {"Authorization": "Bearer test-service-token"}


def test_create_survey_draft_cancel_and_deduplication(client: TestClient) -> None:
    draft_res = client.post(
        "/internal/v1/surveys",
        headers=HEADERS,
        json={
            "buyer_id": 990000000101,
            "category_id": 10,
            "product_name": "iPhone 15",
            "status": "draft",
        },
    )
    assert draft_res.status_code == 200
    draft = draft_res.json()
    assert draft["status"] == "draft"
    assert draft["photo_url"] is None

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

    res = client.get(f"/api/v1/surveys/by-hash/{survey['result_hash']}").json()
    assert res["survey"]["status"] == "completed"
    assert res["survey"]["intermediate_notified_at"] is not None
    assert res["survey"]["final_notified_at"] is not None
