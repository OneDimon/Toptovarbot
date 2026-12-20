import io
import os
from uuid import uuid4

from PIL import Image
import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.errors import CoreError
from core.users.roles import require_ready_role


TEST_DB_URL = os.getenv(
    "CORE_TEST_DATABASE_URL",
    "postgresql://postgres@127.0.0.1:5432/toptovar_test",
)
BOT_TOKEN = "test-bot-token-roles"
SERVICE_TOKEN = "test-service-token-roles"
USER_ID = 990000092001


@pytest.fixture()
def role_client(monkeypatch, tmp_path):
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("CORE_ALLOWED_ORIGINS", "https://testserver")
    monkeypatch.setenv("CORE_MEDIA_DIR", str(tmp_path / "media"))
    pool = DatabasePool(TEST_DB_URL)
    app = create_app(db_pool=pool)

    def remove_fixture():
        with pool.connection() as conn:
            conn.execute(
                "DELETE FROM location_loader_lines WHERE location_loader_id IN "
                "(SELECT id FROM location_loader WHERE user_id = %s)",
                (USER_ID,),
            )
            for query in (
                "DELETE FROM location_loader WHERE user_id = %s",
                "DELETE FROM location WHERE user_id = %s",
                "DELETE FROM core_media WHERE owner_user_id = %s",
                "DELETE FROM contacts WHERE user_id = %s",
                "DELETE FROM core_sessions WHERE user_id = %s",
                "DELETE FROM users WHERE user_id = %s",
            ):
                conn.execute(query, (USER_ID,))

    with TestClient(app, base_url="https://testserver") as client:
        remove_fixture()
        try:
            yield client, pool
        finally:
            remove_fixture()


def _tiny_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(40, 120, 200)).save(buf, format="JPEG")
    return buf.getvalue()


def _login(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/telegram-webapp",
        json={"init_data": build_init_data(USER_ID, BOT_TOKEN)},
    )
    assert response.status_code == 200
    return {"X-TT-CSRF": response.cookies["tt_csrf"], "Origin": "https://testserver"}


def test_role_settings_are_independent_and_rechecked(role_client):
    client, pool = role_client
    assert client.get("/api/v1/me/roles").status_code == 401
    headers = _login(client)
    profiles = client.get("/api/v1/me/roles").json()
    assert profiles["buyer"] == {"ready": False, "missing": ["offerta", "tfone", "city"], "city": None}
    assert not profiles["seller"]["ready"] and not profiles["loader"]["ready"]

    contact = client.post(
        "/internal/v1/users/sync-contact",
        headers={"Authorization": f"Bearer {SERVICE_TOKEN}", "X-TT-Acting-User": str(USER_ID)},
        json={"phone": "+79990001122"},
    )
    assert contact.status_code == 200
    response = client.post(
        "/api/v1/me/onboarding",
        json={"offerta": True, "role": "buyer"},
        headers=headers,
    )
    assert response.status_code == 200
    assert client.patch("/api/v1/me/city", json={"city": "123"}, headers=headers).status_code == 422
    response = client.patch("/api/v1/me/city", json={"city": "Юрьев-Польский"}, headers=headers)
    assert response.status_code == 200

    loader_url = "/api/v1/me/roles/loader"
    assert client.put(loader_url, json={"name_of_place": "Склад"}).status_code == 403
    partial = client.put(loader_url, json={"name_of_place": "Склад"}, headers=headers)
    assert partial.status_code == 200 and partial.json()["buyer"]["ready"]
    assert partial.json()["loader"]["missing"] == ["address"]
    before_invalid = partial.json()["loader"]
    bad_lines = client.put(loader_url, json={"lines": ["4 x"]}, headers=headers)
    assert bad_lines.status_code == 422
    assert client.get("/api/v1/me/roles").json()["loader"] == before_invalid

    # Ветка «Свой вариант» (Склад): достаточно address
    response = client.put(loader_url, json={"name_of_place": "Склад", "address": "ул. Речная, 1"}, headers=headers)
    assert response.status_code == 200 and response.json()["loader"]["ready"]

    # Ветка «р-к Садовод»: требует sector, floar, lines (без address)
    sadovod_partial = client.put(loader_url, json={"name_of_place": "р-к Садовод", "address": ""}, headers=headers)
    assert sadovod_partial.status_code == 200
    assert not sadovod_partial.json()["loader"]["ready"]
    assert sadovod_partial.json()["loader"]["missing"] == ["sector", "floar", "lines"]

    sadovod_ok = client.put(
        loader_url,
        json={"name_of_place": "р-к Садовод", "sector": "А", "floar": "0", "lines": ["1", "4", "04", "8"]},
        headers=headers,
    )
    assert sadovod_ok.status_code == 200 and sadovod_ok.json()["loader"]["ready"]
    assert sadovod_ok.json()["loader"]["location"]["lines"] == ["1", "4", "8"]

    # Ветка «ТЯК Москва»: требует building, floar, lines
    tyak_partial = client.put(loader_url, json={"name_of_place": "ТЯК Москва", "sector": ""}, headers=headers)
    assert tyak_partial.status_code == 200
    assert tyak_partial.json()["loader"]["missing"] == ["building", "floar", "lines"]
    tyak_ok = client.put(
        loader_url,
        json={"name_of_place": "ТЯК Москва", "building": "А", "floar": "2", "lines": ["1", "4"]},
        headers=headers,
    )
    assert tyak_ok.status_code == 200 and tyak_ok.json()["loader"]["ready"]

    seller_url = "/api/v1/seller"
    location = {"name_of_place": "р-к Садовод", "address": "Садовод"}
    assert client.put(f"{seller_url}/location", json=location, headers=headers).status_code == 200
    assert client.put(
        f"{seller_url}/organization", json={"organization": "Не указано"}, headers=headers
    ).status_code == 200
    with pool.connection() as conn:
        conn.execute("INSERT INTO contacts (user_id, contacts_type) VALUES (%s, 'telegram')", (USER_ID,))
        with pytest.raises(CoreError) as rejected:
            require_ready_role(conn, USER_ID, "seller")
        assert rejected.value.details["role"] == "seller"
        assert set(rejected.value.details["missing"]) == {
            "sector",
            "line",
            "location_photo",
            "organization",
            "contacts",
        }
    legacy_profile = client.get(f"{seller_url}/profile")
    assert legacy_profile.status_code == 200 and legacy_profile.json()["contacts"][0]["contacts"] == ""

    assert client.put(
        f"{seller_url}/location", json={**location, "sector": "А", "place": "12"}, headers=headers
    ).status_code == 200
    assert client.put(
        f"{seller_url}/organization", json={"organization": "ИП Тест"}, headers=headers
    ).status_code == 200
    fresh_contact = client.post(
        f"{seller_url}/contacts",
        json={"contacts_type": "telegram", "contacts": "@test_roles"},
        headers={**headers, "Idempotency-Key": str(uuid4())},
    )
    assert fresh_contact.status_code == 201
    profiles = client.get("/api/v1/me/roles").json()
    assert profiles["buyer"]["ready"] and profiles["loader"]["ready"]
    assert not profiles["seller"]["ready"]
    assert profiles["seller"]["missing"] == ["location_photo"]

    photo_upload = client.post(
        f"{seller_url}/location/photo",
        files={"file": ("point.jpg", _tiny_jpeg_bytes(), "image/jpeg")},
        headers=headers,
    )
    assert photo_upload.status_code == 200

    profiles = client.get("/api/v1/me/roles").json()
    assert all(profiles[role]["ready"] for role in ("buyer", "seller", "loader"))
    assert client.get("/api/v1/me").json()["role"] == "buyer"

    with pool.connection() as conn:
        for role in ("buyer", "seller", "loader"):
            require_ready_role(conn, USER_ID, role)
    assert client.delete(f"{seller_url}/contacts/{fresh_contact.json()['id']}", headers=headers).status_code == 204
    profiles = client.get("/api/v1/me/roles").json()
    assert profiles["seller"]["missing"] == ["contacts"]
    assert profiles["buyer"]["ready"] and profiles["loader"]["ready"]
