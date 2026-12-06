from datetime import datetime, timedelta, timezone
import os
import time
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import pytest

from core.app import create_app
from core.auth.security import hash_token
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data

TEST_DB_URL = os.getenv(
    "CORE_TEST_DATABASE_URL",
    "postgresql://postgres@127.0.0.1:5432/toptovar_test",
)
BOT_TOKEN = "test-bot-token-12345"
SERVICE_TOKEN = "test-service-token-12345"


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", SERVICE_TOKEN)
    monkeypatch.setenv("CORE_DATABASE_URL", TEST_DB_URL)

    pool = DatabasePool(TEST_DB_URL)
    pool.open()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM core_bot_login_requests")
            cur.execute("DELETE FROM core_sessions")
            cur.execute("DELETE FROM core_idempotency")
            cur.execute("DELETE FROM location_loader_lines WHERE user_id IN (990001, 990002, 990003)")
            cur.execute("DELETE FROM location_loader WHERE user_id IN (990001, 990002, 990003)")
            cur.execute("DELETE FROM contacts WHERE user_id IN (990001, 990002, 990003)")
            cur.execute("DELETE FROM location WHERE user_id IN (990001, 990002, 990003)")
            cur.execute("DELETE FROM referral WHERE user_id IN (990001, 990002, 990003)")
            cur.execute("DELETE FROM users WHERE user_id IN (990001, 990002, 990003)")

    app = create_app(db_pool=pool)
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


def test_telegram_webapp_invalid_and_expired_init_data(client):
    tc, _ = client
    bad = build_init_data(user_id=990001, bot_token=BOT_TOKEN, bad_sig=True)
    r_bad = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": bad})
    assert r_bad.status_code == 401
    assert r_bad.json()["error"]["code"] == "invalid_init_data"

    exp = build_init_data(user_id=990001, bot_token=BOT_TOKEN, expired=True)
    r_exp = tc.post("/api/v1/auth/telegram-webapp", json={"init_data": exp})
    assert r_exp.status_code == 401
    assert r_exp.json()["error"]["code"] == "init_data_expired"


def test_expired_session_rejected(client):
    tc, pool = client
    _login_webapp(tc, 990001)
    session_cookie = tc.cookies.get("tt_session")
    assert session_cookie

    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE core_sessions SET expires_at = %s WHERE token_hash = %s",
                (datetime.now(timezone.utc) - timedelta(minutes=5), hash_token(session_cookie)),
            )

    r_me = tc.get("/api/v1/me")
    assert r_me.status_code == 401
    assert r_me.json()["error"]["code"] == "session_expired"


def test_bot_login_flow_cancel_expire_and_browser_binding(client):
    tc, pool = client
    r_start = tc.post("/api/v1/auth/bot-login")
    assert r_start.status_code == 200
    body = r_start.json()
    req_id = body["request_id"]
    parsed = urlparse(body["deep_link"])
    code = parse_qs(parsed.query)["start"][0].removeprefix("login_")

    # Another browser without tt_login cookie cannot poll or cancel
    other_tc = TestClient(tc.app, base_url="https://testserver")
    assert other_tc.get(f"/api/v1/auth/bot-login/{req_id}").status_code == 403
    assert other_tc.post(f"/api/v1/auth/bot-login/{req_id}/cancel").status_code == 403

    # Confirm from bot internal endpoint
    r_confirm = tc.post(
        "/internal/v1/auth/bot-login/confirm",
        headers={
            "Authorization": f"Bearer {SERVICE_TOKEN}",
            "X-TT-Acting-User": "990001",
        },
        json={"code": code},
    )
    assert r_confirm.status_code == 200

    # Browser polls and receives session cookies
    r_poll = tc.get(f"/api/v1/auth/bot-login/{req_id}")
    assert r_poll.status_code == 200
    assert r_poll.json()["status"] == "confirmed"
    assert tc.cookies.get("tt_session")
    assert tc.cookies.get("tt_csrf")

    # Cancel flow
    r_start2 = tc.post("/api/v1/auth/bot-login")
    req_id2 = r_start2.json()["request_id"]
    r_cancel = tc.post(f"/api/v1/auth/bot-login/{req_id2}/cancel")
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "cancelled"

    # Expired flow
    r_start3 = tc.post("/api/v1/auth/bot-login")
    req_id3 = r_start3.json()["request_id"]
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE core_bot_login_requests SET expires_at = %s WHERE id = %s",
                (datetime.now(timezone.utc) - timedelta(seconds=10), req_id3),
            )
    r_exp = tc.get(f"/api/v1/auth/bot-login/{req_id3}")
    assert r_exp.status_code == 200
    assert r_exp.json()["status"] == "expired"


def test_csrf_origin_idor_and_role_escalation(client):
    tc, _ = client
    csrf = _login_webapp(tc, 990001)

    # Missing CSRF
    r_no_csrf = tc.patch("/api/v1/me/city", json={"city": "Moscow"})
    assert r_no_csrf.status_code == 403

    # Bad Origin
    r_bad_origin = tc.patch(
        "/api/v1/me/city",
        headers={"X-TT-CSRF": csrf, "Origin": "https://evil.example"},
        json={"city": "Moscow"},
    )
    assert r_bad_origin.status_code == 403

    # Role escalation blocked
    r_admin = tc.patch(
        "/api/v1/me/role",
        headers={"X-TT-CSRF": csrf, "Origin": "https://testserver"},
        json={"role": "admin"},
    )
    assert r_admin.status_code == 422

    # IDOR: user 990001 cannot read 990002 private profile
    other_tc = TestClient(tc.app, base_url="https://testserver")
    _login_webapp(other_tc, 990002)
    r_idor = tc.get("/api/v1/users/990002")
    assert r_idor.status_code == 403


def test_onboarding_double_registration_and_first_sponsor_reg01_to_reg07(client):
    tc, _ = client
    # Create sponsor 990002
    other_tc = TestClient(tc.app, base_url="https://testserver")
    _login_webapp(other_tc, 990002)

    # Create second sponsor 990003
    third_tc = TestClient(tc.app, base_url="https://testserver")
    _login_webapp(third_tc, 990003)

    # REG-01..REG-05: User 990001 logs in, onboarding_required=True until offerta=True & phone
    csrf = _login_webapp(tc, 990001)
    r_me0 = tc.get("/api/v1/me")
    assert r_me0.status_code == 200
    assert r_me0.json()["onboarding_required"] is True

    self_reported = tc.post(
        "/api/v1/me/onboarding",
        headers={"X-TT-CSRF": csrf},
        json={"offerta": True, "phone": "+79990001122"},
    )
    assert self_reported.status_code == 422
    assert self_reported.json()["error"]["code"] == "contact_not_confirmed"
    assert tc.get("/api/v1/me").json()["tfone"] is None

    contact = tc.post(
        "/internal/v1/users/sync-contact",
        headers={"Authorization": f"Bearer {SERVICE_TOKEN}", "X-TT-Acting-User": "990001"},
        json={"phone": "+79990001122"},
    )
    assert contact.status_code == 200
    tamper = tc.post(
        "/api/v1/me/onboarding",
        headers={"X-TT-CSRF": csrf},
        json={"offerta": True, "phone": "+79999999999"},
    )
    assert tamper.status_code == 422
    assert tc.get("/api/v1/me").json()["tfone"] == "+79990001122"

    # Without offerta=True, still onboarding_required=True
    r_no_off = tc.post(
        "/api/v1/me/onboarding",
        headers={"X-TT-CSRF": csrf, "Idempotency-Key": "onb-1"},
        json={"offerta": False, "phone": "+79990001122", "sponsor_code": "990002", "city": "  Kazan  ", "role": "seller"},
    )
    assert r_no_off.status_code == 200
    assert r_no_off.json()["onboarding_required"] is True
    assert r_no_off.json()["sponsor_id"] == 990002
    assert r_no_off.json()["city"] == "Kazan"

    # REG-07: Second onboarding with different sponsor_code must NOT overwrite first sponsor
    r_ok = tc.post(
        "/api/v1/me/onboarding",
        headers={"X-TT-CSRF": csrf, "Idempotency-Key": "onb-2"},
        json={"offerta": True, "sponsor_code": "990003"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["onboarding_required"] is False
    assert r_ok.json()["sponsor_id"] == 990002

    # Empty city -> 422
    r_empty_city = tc.patch(
        "/api/v1/me/city",
        headers={"X-TT-CSRF": csrf},
        json={"city": "   "},
    )
    assert r_empty_city.status_code == 422
