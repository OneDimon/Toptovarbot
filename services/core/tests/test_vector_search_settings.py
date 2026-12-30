import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.embeddings.settings import get_vector_search_settings
from core.migrate import apply_migrations


def _dsn():
    dsn = os.getenv("CORE_TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test")
    assert dsn.rsplit("/", 1)[-1].split("?", 1)[0] == "toptovar_test"
    return dsn


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", "test-bot-token-12345")
    dsn = _dsn()
    apply_migrations(dsn)
    with psycopg.connect(dsn) as conn:
        original = conn.execute(
            "SELECT similarity_threshold, match_limit FROM core_vector_search_settings WHERE id=1"
        ).fetchone()
        for user_id, rights in [(999491, "admin"), (999492, "user")]:
            conn.execute(
                """INSERT INTO users (user_id, name, offerta, tfone, city, rights)
                VALUES (%s, 'Vector settings test', TRUE, '+79990001122', 'Москва', %s)
                ON CONFLICT (user_id) DO UPDATE SET rights = EXCLUDED.rights""",
                (user_id, rights),
            )
        conn.execute(
            "UPDATE core_vector_search_settings SET similarity_threshold=0.60, match_limit=50 WHERE id=1"
        )
        conn.commit()
    with TestClient(create_app(DatabasePool(dsn)), base_url="https://testserver") as tc:
        yield tc, dsn
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """UPDATE core_vector_search_settings
            SET similarity_threshold=%s, match_limit=%s WHERE id=1""",
            original,
        )
        conn.commit()


def _login(tc, user_id):
    init_data = build_init_data(user_id=user_id, bot_token="test-bot-token-12345")
    response = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert response.status_code == 200
    return {"X-TT-CSRF": response.cookies.get("tt_csrf")}


def test_vector_settings_defaults_persist_and_repeat(client):
    tc, dsn = client
    csrf = _login(tc, 999491)
    route = "/api/v1/admin/vector-search-settings"
    defaults = {"similarity_threshold": 0.6, "match_limit": 50}
    body = tc.get(route).json()
    assert body["match_limit"] == 50
    assert abs(body["similarity_threshold"] - 0.6) < 1e-9
    updated = {"similarity_threshold": 0.75, "match_limit": 5}
    for _ in range(2):
        response = tc.put(route, json=updated, headers=csrf)
        assert response.status_code == 200
        assert response.json()["match_limit"] == 5
        assert abs(response.json()["similarity_threshold"] - 0.75) < 1e-9
    with psycopg.connect(dsn, row_factory=psycopg.rows.dict_row) as conn:
        saved = get_vector_search_settings(conn)
        assert saved.match_limit == 5
        assert abs(saved.similarity_threshold - 0.75) < 1e-9
    survey_defaults = tc.get("/api/v1/admin/survey-settings").json()
    assert set(survey_defaults) == {"start_time", "end_time", "cache_ttl_hours", "batch_size"}


@pytest.mark.parametrize("payload", [
    {"similarity_threshold": 1.01, "match_limit": 50},
    {"similarity_threshold": -0.01, "match_limit": 50},
    {"similarity_threshold": 0.6, "match_limit": 0},
    {"similarity_threshold": 0.6, "match_limit": 201},
])
def test_vector_settings_reject_invalid_values_without_write(client, payload):
    tc, _ = client
    csrf = _login(tc, 999491)
    route = "/api/v1/admin/vector-search-settings"
    before = tc.get(route).json()
    response = tc.put(route, json=payload, headers=csrf)
    assert response.status_code == 422
    assert tc.get(route).json() == before


def test_vector_settings_bounds_are_accepted(client):
    tc, _ = client
    csrf = _login(tc, 999491)
    route = "/api/v1/admin/vector-search-settings"
    for payload in (
        {"similarity_threshold": 0, "match_limit": 1},
        {"similarity_threshold": 1, "match_limit": 200},
    ):
        response = tc.put(route, json=payload, headers=csrf)
        assert response.status_code == 200
        assert response.json()["match_limit"] == payload["match_limit"]


def test_vector_settings_access_and_csrf(client):
    tc, _ = client
    route = "/api/v1/admin/vector-search-settings"
    payload = {"similarity_threshold": 0.6, "match_limit": 50}
    assert tc.get(route).status_code == 401
    _login(tc, 999492)
    assert tc.get(route).status_code == 403
    assert tc.put(route, json=payload, headers={"X-TT-CSRF": tc.cookies.get("tt_csrf")}).status_code == 403
    _login(tc, 999491)
    assert tc.put(route, json=payload).status_code == 403
