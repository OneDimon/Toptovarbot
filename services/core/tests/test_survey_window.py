import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations


BOT_TOKEN = "test-bot-token-12345"
BUYER_ID = 999393
INCOMPLETE_ID = 999394


def _dsn():
    dsn = os.getenv("CORE_TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test")
    assert psycopg.conninfo.conninfo_to_dict(dsn).get("dbname") == "toptovar_test"
    return dsn


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    dsn = _dsn()
    apply_migrations(dsn)
    with psycopg.connect(dsn) as conn:
        original = conn.execute(
            "SELECT start_time, end_time, cache_ttl_hours, batch_size FROM core_survey_settings WHERE id=1"
        ).fetchone()
        conn.execute(
            """INSERT INTO users (user_id, name, offerta, tfone, city, rights)
            VALUES (%s, 'Survey window buyer', TRUE, '+79990001122', 'Москва', 'user')
            ON CONFLICT (user_id) DO UPDATE SET city = EXCLUDED.city, offerta = TRUE""",
            (BUYER_ID,),
        )
        conn.execute(
            """INSERT INTO users (user_id, name, offerta, tfone, city, rights)
            VALUES (%s, 'Survey window incomplete', TRUE, '+79990001122', NULL, 'user')
            ON CONFLICT (user_id) DO UPDATE SET city = NULL, offerta = TRUE""",
            (INCOMPLETE_ID,),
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
    init_data = build_init_data(user_id=user_id, bot_token=BOT_TOKEN)
    response = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert response.status_code == 200


def test_window_open_and_closed_follow_moscow_hours(client, monkeypatch):
    tc, _ = client
    _login(tc, BUYER_ID)
    route = "/api/v1/surveys/window"

    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-23T10:00:00+00:00")
    opened = tc.get(route)
    assert opened.status_code == 200
    assert opened.json() == {
        "start_time": "06:00",
        "end_time": "18:00",
        "open": True,
        "next_open_at": None,
    }

    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-23T20:30:00+00:00")
    closed = tc.get(route)
    assert closed.status_code == 200
    body = closed.json()
    assert body["open"] is False
    assert body["start_time"] == "06:00"
    assert body["next_open_at"].startswith("2026-12-24T03:00:00")
    assert "cache_ttl_hours" not in body
    assert "batch_size" not in body


@pytest.mark.parametrize(
    ("now", "is_open"),
    [
        ("2026-12-23T02:59:59+00:00", False),
        ("2026-12-23T03:00:00+00:00", True),
        ("2026-12-23T14:59:59+00:00", True),
        ("2026-12-23T15:00:00+00:00", False),
    ],
)
def test_window_boundaries(client, monkeypatch, now, is_open):
    tc, _ = client
    _login(tc, BUYER_ID)
    monkeypatch.setenv("CORE_FAKE_NOW", now)
    body = tc.get("/api/v1/surveys/window").json()
    assert body["open"] is is_open
    if is_open:
        assert body["next_open_at"] is None
    else:
        assert body["next_open_at"] is not None


def test_window_repeat_and_custom_start(client, monkeypatch):
    tc, dsn = client
    _login(tc, BUYER_ID)
    with psycopg.connect(dsn) as conn:
        conn.execute(
            "UPDATE core_survey_settings SET start_time='07:15', end_time='17:45' WHERE id=1"
        )
        conn.commit()
    monkeypatch.setenv("CORE_FAKE_NOW", "2026-12-23T20:30:00+00:00")
    first = tc.get("/api/v1/surveys/window")
    second = tc.get("/api/v1/surveys/window")
    assert first.status_code == 200 and first.json() == second.json()
    assert first.json()["start_time"] == "07:15"
    assert first.json()["open"] is False


def test_window_access(client):
    tc, _ = client
    route = "/api/v1/surveys/window"
    assert tc.get(route).status_code == 401
    _login(tc, INCOMPLETE_ID)
    assert tc.get(route).status_code == 403
