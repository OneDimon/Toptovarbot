import os

from fastapi.testclient import TestClient
import psycopg
from psycopg.rows import dict_row
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations
from core.notifications import create_user_notification

BOT_TOKEN = "test-bot-token"
SERVICE_TOKEN = "test-notifications-service-token"


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    os.environ.setdefault("BOT_TOKEN", BOT_TOKEN)
    apply_migrations(_test_dsn())


def _seed_user(dsn: str, user_id: int) -> None:
    with psycopg.connect(dsn) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights, subscription, date_end_subscription)
            VALUES (%s, %s, TRUE, '+79990001122', 'Москва', 'user', FALSE, NULL)
            ON CONFLICT (user_id) DO UPDATE SET name = EXCLUDED.name
            """,
            (user_id, f"NotifyUser {user_id}"),
        )
        conn.execute("DELETE FROM user_notifications WHERE user_id = %s", (user_id,))
        conn.commit()


def _login(client: TestClient, user_id: int) -> dict[str, str]:
    init_data = build_init_data(user_id=user_id, bot_token=BOT_TOKEN)
    resp = client.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200, resp.text
    csrf = client.cookies.get("tt_csrf", "")
    return {"X-TT-CSRF": csrf, "Origin": "https://testserver"}


def test_tc_5_1_lifecycle_mark_read_idempotency_and_read_all(monkeypatch) -> None:
    """TC-5.1 (POS, IDEMP): create 3 -> unread=3 -> mark 1 -> unread=2 -> replay -> 2 -> read-all -> 0 -> replay -> 0."""
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", SERVICE_TOKEN)

    dsn = _test_dsn()
    uid = 990000901001
    _seed_user(dsn, uid)

    app = create_app(DatabasePool(dsn))
    internal_headers = {"Authorization": f"Bearer {SERVICE_TOKEN}"}

    with TestClient(app, base_url="https://testserver") as client:
        # POS: create 2 via internal API and 1 via Python helper
        r1 = client.post(
            "/internal/v1/notifications",
            json={
                "user_id": uid,
                "category": "wallet",
                "severity": "success",
                "title": "Пополнение зачислено",
                "body": "На баланс начислено 100 коинов.",
                "action_url": "/cabinet/wallet",
                "action_label": "Открыть кошелёк",
                "payload": {"amount": 100},
            },
            headers=internal_headers,
        )
        assert r1.status_code == 201, r1.text
        n1 = r1.json()
        assert n1["user_id"] == uid
        assert n1["is_read"] is False
        assert n1["read_at"] is None
        assert n1["action_url"] == "/cabinet/wallet"
        assert n1["payload"] == {"amount": 100}

        r2 = client.post(
            "/internal/v1/notifications",
            json={
                "user_id": uid,
                "category": "moderation",
                "severity": "warning",
                "title": "Проверка локации",
                "body": "Проверьте комментарий модератора.",
            },
            headers=internal_headers,
        )
        assert r2.status_code == 201, r2.text
        n2 = r2.json()

        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            n3_dto = create_user_notification(
                conn,
                user_id=uid,
                category="system",
                severity="info",
                title="Системное сообщение",
                body="Добро пожаловать!",
            )
            n3_id = n3_dto.id

        headers = _login(client, uid)

        # Unread count == 3
        uc = client.get("/api/v1/notifications/unread-count")
        assert uc.status_code == 200, uc.text
        assert uc.json() == {"unread_count": 3}

        # List returns 3 items newest-first
        lst = client.get("/api/v1/notifications")
        assert lst.status_code == 200, lst.text
        body = lst.json()
        assert body["total"] == 3
        assert body["unread_count"] == 3
        assert [item["id"] for item in body["items"]] == [n3_id, n2["id"], n1["id"]]

        # POS: mark 1 read -> unread_count == 2
        mr1 = client.post(f"/api/v1/notifications/{n1['id']}/read", headers=headers)
        assert mr1.status_code == 200, mr1.text
        assert mr1.json() == {"id": n1["id"], "is_read": True, "unread_count": 2}

        uc2 = client.get("/api/v1/notifications/unread-count")
        assert uc2.status_code == 200
        assert uc2.json() == {"unread_count": 2}

        # IDEMP: replay mark same notification read -> still 2
        mr1_replay = client.post(f"/api/v1/notifications/{n1['id']}/read", headers=headers)
        assert mr1_replay.status_code == 200, mr1_replay.text
        assert mr1_replay.json() == {"id": n1["id"], "is_read": True, "unread_count": 2}

        # POS: read-all -> marked_count == 2, unread_count == 0
        ra1 = client.post("/api/v1/notifications/read-all", headers=headers)
        assert ra1.status_code == 200, ra1.text
        assert ra1.json() == {"marked_count": 2, "unread_count": 0}

        uc3 = client.get("/api/v1/notifications/unread-count")
        assert uc3.status_code == 200
        assert uc3.json() == {"unread_count": 0}

        # IDEMP: replay read-all -> marked_count == 0, unread_count == 0
        ra2 = client.post("/api/v1/notifications/read-all", headers=headers)
        assert ra2.status_code == 200, ra2.text
        assert ra2.json() == {"marked_count": 0, "unread_count": 0}


def test_tc_5_2_isolation_and_auth(monkeypatch) -> None:
    """TC-5.2 (SEC, NEG): cross-user isolation, 404 on foreign read, read-all isolation, and 401 unauthenticated."""
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", SERVICE_TOKEN)

    dsn = _test_dsn()
    user_a = 990000902001
    user_b = 990000902002
    _seed_user(dsn, user_a)
    _seed_user(dsn, user_b)

    app = create_app(DatabasePool(dsn))
    internal_headers = {"Authorization": f"Bearer {SERVICE_TOKEN}"}

    # Unauthenticated requests -> 401
    with TestClient(app, base_url="https://testserver") as anon_client:
        assert anon_client.get("/api/v1/notifications").status_code == 401
        assert anon_client.get("/api/v1/notifications/unread-count").status_code == 401

        # With CSRF cookie+header but without session cookie -> 401
        anon_client.cookies.set("tt_csrf", "csrf-only-token")
        csrf_headers = {"X-TT-CSRF": "csrf-only-token", "Origin": "https://testserver"}
        assert anon_client.post("/api/v1/notifications/1/read", headers=csrf_headers).status_code == 401
        assert anon_client.post("/api/v1/notifications/read-all", headers=csrf_headers).status_code == 401

        # Internal endpoint auth checks
        assert (
            anon_client.post(
                "/internal/v1/notifications",
                json={"user_id": user_a, "title": "T", "body": "B"},
            ).status_code
            == 401
        )
        assert (
            anon_client.post(
                "/internal/v1/notifications",
                json={"user_id": user_a, "title": "T", "body": "B"},
                headers={"Authorization": "Bearer wrong-token"},
            ).status_code
            == 403
        )

    with TestClient(app, base_url="https://testserver") as client:
        # Seed notifications for user A
        r_a = client.post(
            "/internal/v1/notifications",
            json={
                "user_id": user_a,
                "category": "order",
                "title": "Секрет пользователя A",
                "body": "Личное уведомление A",
            },
            headers=internal_headers,
        )
        assert r_a.status_code == 201, r_a.text
        notif_a_id = r_a.json()["id"]

        # Login as user B
        headers_b = _login(client, user_b)

        # User B sees 0 of user A's notifications
        lst_b = client.get("/api/v1/notifications")
        assert lst_b.status_code == 200
        assert lst_b.json() == {"total": 0, "unread_count": 0, "items": []}
        assert client.get("/api/v1/notifications/unread-count").json() == {"unread_count": 0}

        # User B gets 404 when trying to mark user A's notification read
        r_foreign = client.post(f"/api/v1/notifications/{notif_a_id}/read", headers=headers_b)
        assert r_foreign.status_code == 404
        assert r_foreign.json()["error"]["code"] == "notification_not_found"

        # User B gets 404 on nonexistent id
        r_missing = client.post("/api/v1/notifications/999999999/read", headers=headers_b)
        assert r_missing.status_code == 404
        assert r_missing.json()["error"]["code"] == "notification_not_found"

        # User B's read-all does not affect user A
        r_b_all = client.post("/api/v1/notifications/read-all", headers=headers_b)
        assert r_b_all.status_code == 200
        assert r_b_all.json() == {"marked_count": 0, "unread_count": 0}

        # Verify user A still has 1 unread notification
        _login(client, user_a)
        lst_a = client.get("/api/v1/notifications")
        assert lst_a.status_code == 200
        assert lst_a.json()["total"] == 1
        assert lst_a.json()["unread_count"] == 1
        assert lst_a.json()["items"][0]["is_read"] is False


def test_filters_empty_state_pagination_and_action_url_validation(monkeypatch) -> None:
    """BND + NEU + NEG: category & unread_only filters, pagination, empty state, and invalid action_url 422."""
    monkeypatch.setenv("CORE_ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("CORE_SERVICE_TOKEN", SERVICE_TOKEN)

    dsn = _test_dsn()
    uid = 990000903001
    _seed_user(dsn, uid)

    app = create_app(DatabasePool(dsn))
    internal_headers = {"Authorization": f"Bearer {SERVICE_TOKEN}"}

    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, uid)

        # NEU: empty state before any notifications exist
        empty_list = client.get("/api/v1/notifications")
        assert empty_list.status_code == 200
        assert empty_list.json() == {"total": 0, "unread_count": 0, "items": []}
        assert client.get("/api/v1/notifications/unread-count").json() == {"unread_count": 0}
        assert client.post("/api/v1/notifications/read-all", headers=headers).json() == {
            "marked_count": 0,
            "unread_count": 0,
        }

        # NEG: invalid action_url values rejected with 422
        for bad_url in (
            "javascript:alert(1)",
            "https://evil.com",
            "//evil.com",
            "/has space",
            "/has\nnewline",
            "relative-without-slash",
        ):
            r_bad = client.post(
                "/internal/v1/notifications",
                json={
                    "user_id": uid,
                    "title": "Bad URL",
                    "body": "Should fail",
                    "action_url": bad_url,
                },
                headers=internal_headers,
            )
            assert r_bad.status_code == 422, f"{bad_url!r} -> {r_bad.status_code}: {r_bad.text}"
            assert r_bad.json()["error"]["code"] == "invalid_action_url"

        # BND: whitespace-only action_url normalized to None; valid relative URL accepted
        r_ws = client.post(
            "/internal/v1/notifications",
            json={
                "user_id": uid,
                "category": "wallet",
                "title": "Кошелёк 1",
                "body": "Детали 1",
                "action_url": "   ",
            },
            headers=internal_headers,
        )
        assert r_ws.status_code == 201, r_ws.text
        assert r_ws.json()["action_url"] is None
        w1_id = r_ws.json()["id"]

        r_ok_url = client.post(
            "/internal/v1/notifications",
            json={
                "user_id": uid,
                "category": "wallet",
                "title": "Кошелёк 2",
                "body": "Детали 2",
                "action_url": "/cabinet/wallet?tab=history",
            },
            headers=internal_headers,
        )
        assert r_ok_url.status_code == 201, r_ok_url.text
        assert r_ok_url.json()["action_url"] == "/cabinet/wallet?tab=history"

        r_sys = client.post(
            "/internal/v1/notifications",
            json={
                "user_id": uid,
                "category": "system",
                "title": "Система 1",
                "body": "Детали 3",
            },
            headers=internal_headers,
        )
        assert r_sys.status_code == 201, r_sys.text

        # Mark w1 read so we have 1 read wallet, 1 unread wallet, 1 unread system
        assert client.post(f"/api/v1/notifications/{w1_id}/read", headers=headers).status_code == 200

        # Filter by category=wallet
        cat_wallet = client.get("/api/v1/notifications?category=wallet")
        assert cat_wallet.status_code == 200
        assert cat_wallet.json()["total"] == 2
        assert cat_wallet.json()["unread_count"] == 2
        assert len(cat_wallet.json()["items"]) == 2

        # Filter by category=wallet & unread_only=true
        cat_wallet_unread = client.get("/api/v1/notifications?category=wallet&unread_only=true")
        assert cat_wallet_unread.status_code == 200
        assert cat_wallet_unread.json()["total"] == 1
        assert cat_wallet_unread.json()["unread_count"] == 2
        assert cat_wallet_unread.json()["items"][0]["title"] == "Кошелёк 2"

        # Filter by unread_only=true across all categories
        all_unread = client.get("/api/v1/notifications?unread_only=true")
        assert all_unread.status_code == 200
        assert all_unread.json()["total"] == 2
        assert all_unread.json()["unread_count"] == 2

        # NEU: category with no matches
        no_match = client.get("/api/v1/notifications?category=nonexistent")
        assert no_match.status_code == 200
        assert no_match.json() == {"total": 0, "unread_count": 2, "items": []}

        # BND: pagination limit & offset + invalid bounds
        page = client.get("/api/v1/notifications?limit=1&offset=1")
        assert page.status_code == 200
        assert page.json()["total"] == 3
        assert len(page.json()["items"]) == 1
        assert page.json()["items"][0]["title"] == "Кошелёк 2"

        assert client.get("/api/v1/notifications?limit=0").status_code == 422
        assert client.get("/api/v1/notifications?limit=101").status_code == 422
        assert client.get("/api/v1/notifications?offset=-1").status_code == 422
