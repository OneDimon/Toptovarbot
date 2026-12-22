from concurrent.futures import ThreadPoolExecutor
import os
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import psycopg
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
    os.environ.setdefault("BOT_TOKEN", "test-bot-token")
    apply_migrations(_test_dsn())


def _login(client: TestClient, user_id: int) -> dict[str, str]:
    bot_token = os.getenv("BOT_TOKEN", "test-bot-token")
    init_data = build_init_data(user_id=user_id, bot_token=bot_token)
    resp = client.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200, resp.text
    csrf = client.cookies.get("tt_csrf", "")
    return {"X-TT-CSRF": csrf, "Origin": "https://testserver"}


def _seed_user(
    conn: psycopg.Connection,
    user_id: int,
    name: str,
    organization: str | None = None,
    market: str | None = None,
    address: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO users (user_id, name, organization, offerta, tfone, city, rights)
        VALUES (%s, %s, %s, TRUE, '+79990001122', 'Москва', 'user')
        ON CONFLICT (user_id) DO UPDATE SET name = EXCLUDED.name, organization = EXCLUDED.organization
        """,
        (user_id, name, organization),
    )
    if market:
        conn.execute("DELETE FROM location WHERE user_id = %s", (user_id,))
        conn.execute(
            """
            INSERT INTO location (user_id, name_of_place, sector, line, place, address, photo, verified)
            VALUES (%s, %s, 'А', '4', '12', %s, 'img/loc.jpg', TRUE)
            """,
            (user_id, market, address or ""),
        )


def _cleanup(conn: psycopg.Connection, user_ids: list[int]) -> None:
    conn.execute(
        "DELETE FROM core_outbox WHERE event_type = 'chat.message_received' AND aggregate_id IN (SELECT id::text FROM chat_messages WHERE sender_id = ANY(%s))",
        (user_ids,),
    )
    conn.execute("DELETE FROM user_notifications WHERE user_id = ANY(%s)", (user_ids,))
    conn.execute("DELETE FROM chat_messages WHERE sender_id = ANY(%s)", (user_ids,))
    conn.execute(
        "DELETE FROM chat_rooms WHERE room_type = 'direct' AND (buyer_id = ANY(%s) OR seller_id = ANY(%s))",
        (user_ids, user_ids),
    )
    conn.execute("DELETE FROM location WHERE user_id = ANY(%s)", (user_ids,))
    conn.execute("DELETE FROM users WHERE user_id = ANY(%s)", (user_ids,))


def test_direct_chat_community_idempotency_and_cross_notifications() -> None:
    """TC-38.1, TC-38.2, TC-38.3, TC-38.5, TC-38.8, TC-38.9."""
    dsn = _test_dsn()
    buyer_id = 990000993001
    seller_id = 990000993002
    all_ids = [buyer_id, seller_id]

    with psycopg.connect(dsn) as conn:
        _cleanup(conn, all_ids)
        _seed_user(conn, buyer_id, "Покупатель Чат")
        _seed_user(conn, seller_id, "Продавец Имя", "ИП АльфаТочка", "р-к Садовод", "пав 7")
        conn.commit()

    try:
        app = create_app(DatabasePool(dsn))
        with TestClient(app, base_url="https://testserver") as buyer_client:
            b_headers = _login(buyer_client, buyer_id)

            # TC-38.1: open direct chat -> title & subtitle are point title and address (no product/price)
            open_resp = buyer_client.post("/api/v1/chats/direct", headers=b_headers, json={"seller_id": seller_id})
            assert open_resp.status_code == 200, open_resp.text
            room = open_resp.json()
            assert room["room_type"] == "direct"
            assert room["title"] == "ИП АльфаТочка"
            assert "р-к Садовод" in room["subtitle"]
            assert "пав 7" in room["subtitle"]
            assert "₽" not in room["title"]
            room_id = room["id"]

            # TC-38.5: repeat open returns the same room
            open_again = buyer_client.post("/api/v1/chats/direct", headers=b_headers, json={"seller_id": seller_id})
            assert open_again.status_code == 200
            assert open_again.json()["id"] == room_id

            # TC-38.5 + TC-38.8: send message with idempotency key and XSS/SQLi payload
            xss_text = "<script>alert(1)</script> '; DROP TABLE chat_messages; --"
            msg_resp = buyer_client.post(
                f"/api/v1/chats/{room_id}/messages",
                headers={**b_headers, "Idempotency-Key": "chat-msg-key-1"},
                json={"body": xss_text},
            )
            assert msg_resp.status_code == 201, msg_resp.text
            assert msg_resp.json()["idempotent_replay"] is False
            msg_id = msg_resp.json()["message"]["id"]
            assert msg_resp.json()["message"]["body"] == xss_text

            # Replay returns 200 and same message ID
            replay_resp = buyer_client.post(
                f"/api/v1/chats/{room_id}/messages",
                headers={**b_headers, "Idempotency-Key": "chat-msg-key-1"},
                json={"body": xss_text},
            )
            assert replay_resp.status_code == 200
            assert replay_resp.json()["idempotent_replay"] is True
            assert replay_resp.json()["message"]["id"] == msg_id

            # TC-38.9: verify notification & outbox event created for seller
            with psycopg.connect(dsn) as conn:
                notif = conn.execute(
                    "SELECT category, action_url FROM user_notifications WHERE user_id = %s AND category = 'chat' ORDER BY id DESC LIMIT 1",
                    (seller_id,),
                ).fetchone()
                assert notif is not None
                assert notif[0] == "chat"
                assert notif[1] == f"/chats/{room_id}"

                outbox_row = conn.execute(
                    "SELECT event_type, payload FROM core_outbox WHERE event_type = 'chat.message_received' AND aggregate_id = %s",
                    (str(msg_id),),
                ).fetchone()
                assert outbox_row is not None
                event_payload = outbox_row[1]
                assert event_payload["recipient_id"] == seller_id
                assert event_payload["room_id"] == room_id

            # Verify OutboxWorker handles chat.message_received
            worker = OutboxWorker(bot_token="test-token", service_token="svc", link_bot="https://t.me/test")
            mock_resp = MagicMock(status_code=200)
            mock_resp.json.return_value = {"ok": True}
            with patch("httpx.Client.post", return_value=mock_resp):
                status, err = worker.deliver_event(
                    {"event_type": "chat.message_received", "payload": event_payload}
                )
            assert status == "published", err

            # TC-38.2: Community chat exists, accepts messages, and paginates via before_id
            list_resp = buyer_client.get("/api/v1/chats")
            assert list_resp.status_code == 200
            chats_data = list_resp.json()
            community = chats_data["community"]
            assert community["title"] == "Чат сообщества"
            assert community["subtitle"] == "Обсуждения и вопросы участников"
            assert any(r["id"] == room_id for r in chats_data["direct"])

            comm_id = community["id"]
            for i in range(3):
                r = buyer_client.post(
                    f"/api/v1/chats/{comm_id}/messages",
                    headers=b_headers,
                    json={"body": f"Сообщение сообщества {i}"},
                )
                assert r.status_code == 201

            page1 = buyer_client.get(f"/api/v1/chats/{comm_id}/messages", params={"limit": 2})
            assert page1.status_code == 200
            p1 = page1.json()
            assert len(p1["items"]) == 2
            assert p1["has_more"] is True
            assert p1["next_before_id"] is not None

            page2 = buyer_client.get(
                f"/api/v1/chats/{comm_id}/messages",
                params={"limit": 2, "before_id": p1["next_before_id"]},
            )
            assert page2.status_code == 200
            assert len(page2.json()["items"]) >= 1

        # TC-38.3: seller also sees the direct room in their permanent list
        with TestClient(app, base_url="https://testserver") as seller_client:
            _login(seller_client, seller_id)
            s_chats = seller_client.get("/api/v1/chats")
            assert s_chats.status_code == 200
            assert any(r["id"] == room_id for r in s_chats.json()["direct"])
    finally:
        with psycopg.connect(dsn) as conn:
            _cleanup(conn, all_ids)
            conn.commit()


def test_chat_security_boundaries_and_concurrency() -> None:
    """TC-38.4, TC-38.6, TC-38.7."""
    dsn = _test_dsn()
    buyer_id = 990000993101
    seller_id = 990000993102
    intruder_id = 990000993103
    all_ids = [buyer_id, seller_id, intruder_id]

    with psycopg.connect(dsn) as conn:
        _cleanup(conn, all_ids)
        _seed_user(conn, buyer_id, "Покупатель Гонка")
        _seed_user(conn, seller_id, "Продавец Гонка", "Склад Гонка", "ТЯК Москва")
        _seed_user(conn, intruder_id, "Посторонний")
        conn.commit()

    try:
        app = create_app(DatabasePool(dsn))
        # TC-38.6: unauthenticated -> 401
        with TestClient(app, base_url="https://testserver") as anon:
            assert anon.get("/api/v1/chats").status_code == 401

        # TC-38.7: concurrent open_direct_chat yields exactly 1 room
        def _open_once(_: int) -> int:
            with TestClient(app, base_url="https://testserver") as c:
                h = _login(c, buyer_id)
                r = c.post("/api/v1/chats/direct", headers=h, json={"seller_id": seller_id})
                assert r.status_code == 200, r.text
                return int(r.json()["id"])

        with ThreadPoolExecutor(max_workers=2) as pool:
            ids = list(pool.map(_open_once, [1, 2]))
        assert ids[0] == ids[1]
        room_id = ids[0]

        with psycopg.connect(dsn) as conn:
            cnt = conn.execute(
                "SELECT COUNT(*) FROM chat_rooms WHERE room_type = 'direct' AND buyer_id = %s AND seller_id = %s",
                (buyer_id, seller_id),
            ).fetchone()[0]
            assert cnt == 1

        # TC-38.4 + TC-38.6: validation, CSRF, and 403/404 isolation
        with TestClient(app, base_url="https://testserver") as buyer_client:
            b_headers = _login(buyer_client, buyer_id)
            assert buyer_client.post("/api/v1/chats/direct", json={"seller_id": seller_id}).status_code == 403
            assert buyer_client.post("/api/v1/chats/direct", headers=b_headers, json={"seller_id": buyer_id}).status_code == 422
            assert buyer_client.post("/api/v1/chats/direct", headers=b_headers, json={"seller_id": 999999999999}).status_code == 404
            assert buyer_client.post(f"/api/v1/chats/{room_id}/messages", headers=b_headers, json={"body": "   "}).status_code == 422
            assert buyer_client.post(f"/api/v1/chats/{room_id}/messages", headers=b_headers, json={"body": "x" * 2001}).status_code == 422
            assert buyer_client.get("/api/v1/chats/999999999/messages").status_code == 404

        with TestClient(app, base_url="https://testserver") as intruder_client:
            i_headers = _login(intruder_client, intruder_id)
            assert intruder_client.get(f"/api/v1/chats/{room_id}/messages").status_code == 403
            assert intruder_client.post(
                f"/api/v1/chats/{room_id}/messages",
                headers=i_headers,
                json={"body": "Вторжение"},
            ).status_code == 403
    finally:
        with psycopg.connect(dsn) as conn:
            _cleanup(conn, all_ids)
            conn.commit()
