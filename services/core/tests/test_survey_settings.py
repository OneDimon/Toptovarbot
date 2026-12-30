import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations
from core.survey.settings import get_survey_settings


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
            "SELECT start_time, end_time, cache_ttl_hours, batch_size FROM core_survey_settings WHERE id=1"
        ).fetchone()
        for user_id, rights in [(999391, "admin"), (999392, "user")]:
            conn.execute(
                """INSERT INTO users (user_id, name, offerta, tfone, city, rights)
                VALUES (%s, 'Survey settings test', TRUE, '+79990001122', 'Москва', %s)
                ON CONFLICT (user_id) DO UPDATE SET rights = EXCLUDED.rights""",
                (user_id, rights),
            )
        conn.execute(
            "UPDATE core_survey_settings SET start_time='06:00', end_time='18:00', cache_ttl_hours=72, batch_size=50 WHERE id=1"
        )
        conn.commit()
    with TestClient(create_app(DatabasePool(dsn)), base_url="https://testserver") as tc:
        yield tc, dsn
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """UPDATE core_survey_settings SET start_time=%s, end_time=%s,
            cache_ttl_hours=%s, batch_size=%s WHERE id=1""",
            original,
        )
        conn.commit()


def _login(tc, user_id):
    init_data = build_init_data(user_id=user_id, bot_token="test-bot-token-12345")
    response = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert response.status_code == 200
    return {"X-TT-CSRF": response.cookies.get("tt_csrf")}


def test_settings_persist_and_repeat(client):
    tc, dsn = client
    csrf = _login(tc, 999391)
    route = "/api/v1/admin/survey-settings"
    defaults = {"start_time": "06:00", "end_time": "18:00", "cache_ttl_hours": 72, "batch_size": 50}
    assert tc.get(route).json() == defaults
    updated = {"start_time": "07:15", "end_time": "17:45", "cache_ttl_hours": 120, "batch_size": 1000}
    for _ in range(2):
        response = tc.put(route, json=updated, headers=csrf)
        assert response.status_code == 200 and response.json() == updated
    with psycopg.connect(dsn, row_factory=psycopg.rows.dict_row) as conn:
        assert get_survey_settings(conn).model_dump() == updated
    assert tc.get(route).json() == updated


@pytest.mark.parametrize("patch", [
    {"start_time": "18:00"}, {"start_time": "25:00"}, {"end_time": "06:00"},
    {"cache_ttl_hours": 23}, {"cache_ttl_hours": 121},
    {"batch_size": 0}, {"batch_size": 1001},
])
def test_settings_reject_invalid_values_without_write(client, patch):
    tc, _ = client
    csrf = _login(tc, 999391)
    route = "/api/v1/admin/survey-settings"
    before = tc.get(route).json()
    response = tc.put(route, json={**before, **patch}, headers=csrf)
    assert response.status_code == 422
    assert tc.get(route).json() == before


def test_settings_access_and_csrf(client):
    tc, _ = client
    route = "/api/v1/admin/survey-settings"
    payload = {"start_time": "06:00", "end_time": "18:00", "cache_ttl_hours": 72, "batch_size": 50}
    assert tc.get(route).status_code == 401
    _login(tc, 999392)
    assert tc.get(route).status_code == 403
    assert tc.put(route, json=payload, headers={"X-TT-CSRF": tc.cookies.get("tt_csrf")}).status_code == 403
    _login(tc, 999391)
    assert tc.put(route, json=payload).status_code == 403
