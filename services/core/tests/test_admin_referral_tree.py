import os

from fastapi.testclient import TestClient
import psycopg
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    os.environ.setdefault("BOT_TOKEN", "test-bot-token")
    apply_migrations(_test_dsn())


def _login(client: TestClient, user_id: int) -> None:
    bot_token = os.getenv("BOT_TOKEN", "test-bot-token")
    init_data = build_init_data(user_id=user_id, bot_token=bot_token)
    resp = client.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200, resp.text


def _seed_user(conn: psycopg.Connection, user_id: int, name: str, rights: str = "user") -> None:
    conn.execute(
        """
        INSERT INTO users (user_id, name, offerta, tfone, city, rights)
        VALUES (%s, %s, TRUE, '+79990001122', 'Москва', %s)
        ON CONFLICT (user_id) DO UPDATE SET name = EXCLUDED.name, rights = EXCLUDED.rights
        """,
        (user_id, name, rights),
    )


def _seed_rank_config(conn: psycopg.Connection) -> None:
    rows = [
        ("ASSISTANT", 0, 0, 0, 0, 0, 0, 0, 0),
        ("STAR_1", 100, 10, 50, 5, 5, 10, 20, 1),
        ("STAR_2", 300, 20, 150, 10, 5, 15, 30, 2),
        ("DIRECTOR", 1000, 50, 500, 20, 10, 25, 50, 4),
    ]
    for row in rows:
        conn.execute(
            """
            INSERT INTO rank_config (
                rank_name, min_nso, min_lo_month, min_lgo_month,
                discount_lo_pct, discount_go_min_pct, discount_go_max_pct,
                subscription_cost, sort_order
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (rank_name) DO UPDATE SET
                min_nso = EXCLUDED.min_nso,
                subscription_cost = EXCLUDED.subscription_cost,
                sort_order = EXCLUDED.sort_order
            """,
            row,
        )


def _cleanup_ids(conn: psycopg.Connection, user_ids: list[int]) -> None:
    conn.execute("DELETE FROM referral WHERE user_id = ANY(%s)", (user_ids,))
    conn.execute("DELETE FROM users WHERE user_id = ANY(%s)", (user_ids,))


def test_admin_referral_roots_single_root_preload_and_children() -> None:
    """POS: admin sees single root with preloaded children and can expand deeper nodes."""
    dsn = _test_dsn()
    admin_id = 990000991001
    root_id = 990000991010
    child_a = 990000991011
    child_b = 990000991012
    grandchild = 990000991013
    all_ids = [admin_id, root_id, child_a, child_b, grandchild]

    with psycopg.connect(dsn) as conn:
        _seed_rank_config(conn)
        conn.execute("DELETE FROM referral")
        _seed_user(conn, admin_id, "Админ Тест Дерево", rights="admin")
        _seed_user(conn, root_id, "Главный Корень")
        _seed_user(conn, child_a, "Ветка Альфа")
        _seed_user(conn, child_b, "Ветка Бета")
        _seed_user(conn, grandchild, "Внук Гамма")

        conn.execute(
            """
            INSERT INTO referral (user_id, link, referrer_id, points, group_points, sop, status, balance)
            VALUES
                (%s, %s, %s, 100, 500, 600, 'DIRECTOR', 200),
                (%s, %s, %s, 80, 120, 200, 'STAR_2', 50),
                (%s, %s, %s, 0, 0, 0, 'ASSISTANT', 0),
                (%s, %s, %s, 25, 0, 25, 'STAR_1', 10)
            """,
            (
                root_id, str(root_id), root_id,
                child_a, str(child_a), root_id,
                child_b, str(child_b), root_id,
                grandchild, str(grandchild), child_a,
            ),
        )
        conn.commit()

    try:
        app = create_app(DatabasePool(dsn))
        with TestClient(app, base_url="https://testserver") as client:
            _login(client, admin_id)

            resp = client.get("/api/v1/admin/referral/roots", params={"children_limit": 1})
            assert resp.status_code == 200, resp.text
            data = resp.json()
            assert data["mode"] == "roots"
            assert data["total_referral_users"] == 4
            assert data["total"] == 1
            assert data["has_more"] is False
            assert len(data["items"]) == 1

            root = data["items"][0]
            assert root["user_id"] == root_id
            assert root["children_count"] == 2
            assert root["has_more_children"] is True
            assert len(root["children"]) == 1
            assert root["children"][0]["user_id"] == child_a

            # Admin expands another user's branch via /tree/children
            children_resp = client.get(
                "/api/v1/referral/tree/children",
                params={"parent_id": child_a, "limit": 10, "offset": 0},
            )
            assert children_resp.status_code == 200, children_resp.text
            ch_data = children_resp.json()
            assert ch_data["total"] == 1
            assert ch_data["items"][0]["user_id"] == grandchild

            # Admin opens arbitrary user's tree via /tree?user_id=...
            subtree_resp = client.get(
                "/api/v1/referral/tree",
                params={"user_id": child_a, "children_limit": 10},
            )
            assert subtree_resp.status_code == 200, subtree_resp.text
            assert subtree_resp.json()["root_user_id"] == child_a
    finally:
        with psycopg.connect(dsn) as conn:
            _cleanup_ids(conn, all_ids)
            conn.commit()


def test_admin_referral_roots_search_pagination_and_neu() -> None:
    """POS (search) + BND (pagination/validation) + NEU/IDEMP + DATA/SQL."""
    dsn = _test_dsn()
    admin_id = 990000991101
    root_1 = 990000991110
    root_2 = 990000991111
    nested_active = 990000991112
    nested_idle = 990000991113
    all_ids = [admin_id, root_1, root_2, nested_active, nested_idle]

    with psycopg.connect(dsn) as conn:
        _seed_rank_config(conn)
        conn.execute("DELETE FROM referral")
        _seed_user(conn, admin_id, "Админ Поиск", rights="admin")
        _seed_user(conn, root_1, "Корень Один")
        _seed_user(conn, root_2, "Корень Два")
        _seed_user(conn, nested_active, "Искомый Активный Юзер")
        _seed_user(conn, nested_idle, "Спящий Участник")

        conn.execute(
            """
            INSERT INTO referral (user_id, link, referrer_id, points, group_points, sop, status, balance)
            VALUES
                (%s, %s, %s, 50, 100, 150, 'STAR_2', 10),
                (%s, %s, %s, 20, 0, 20, 'STAR_1', 5),
                (%s, %s, %s, 40, 20, 60, 'STAR_1', 30),
                (%s, %s, %s, 0, 0, 0, 'ASSISTANT', 0)
            """,
            (
                root_1, str(root_1), root_1,
                root_2, str(root_2), root_2,
                nested_active, str(nested_active), root_1,
                nested_idle, str(nested_idle), nested_active,
            ),
        )
        conn.commit()

    try:
        app = create_app(DatabasePool(dsn))
        with TestClient(app, base_url="https://testserver") as client:
            _login(client, admin_id)

            # BND: pagination over 2 roots
            page1 = client.get("/api/v1/admin/referral/roots", params={"limit": 1, "offset": 0})
            assert page1.status_code == 200
            p1 = page1.json()
            assert p1["mode"] == "roots"
            assert p1["total"] == 2
            assert p1["has_more"] is True
            assert len(p1["items"]) == 1

            page2 = client.get("/api/v1/admin/referral/roots", params={"limit": 1, "offset": 1})
            assert page2.status_code == 200
            p2 = page2.json()
            assert p2["has_more"] is False
            assert len(p2["items"]) == 1
            assert p2["items"][0]["user_id"] != p1["items"][0]["user_id"]

            # POS: search mode finds non-root user by name
            by_name = client.get("/api/v1/admin/referral/roots", params={"q": "Искомый"})
            assert by_name.status_code == 200
            bn = by_name.json()
            assert bn["mode"] == "search"
            assert bn["total"] == 1
            assert bn["items"][0]["user_id"] == nested_active

            # POS: search mode finds non-root user by ID + status + active filter
            by_id = client.get(
                "/api/v1/admin/referral/roots",
                params={"q": str(nested_active), "status": "STAR_1", "active": "active"},
            )
            assert by_id.status_code == 200
            assert [item["user_id"] for item in by_id.json()["items"]] == [nested_active]

            # POS: filter by inactive
            inactive = client.get("/api/v1/admin/referral/roots", params={"active": "inactive"})
            assert inactive.status_code == 200
            assert [item["user_id"] for item in inactive.json()["items"]] == [nested_idle]

            # NEU / IDEMP: repeated identical request returns identical payload
            repeat = client.get("/api/v1/admin/referral/roots", params={"q": "Искомый"})
            assert repeat.status_code == 200
            assert repeat.json() == bn

            # NEU: unknown sort falls back safely to points_desc
            bad_sort = client.get("/api/v1/admin/referral/roots", params={"sort": "drop_table; --"})
            assert bad_sort.status_code == 200
            assert bad_sort.json()["total"] == 2

            # BND: validation errors
            assert client.get("/api/v1/admin/referral/roots", params={"limit": 0}).status_code == 422
            assert client.get("/api/v1/admin/referral/roots", params={"limit": 101}).status_code == 422
            assert client.get("/api/v1/admin/referral/roots", params={"offset": -1}).status_code == 422

            # NEG / BND: empty search result
            empty = client.get("/api/v1/admin/referral/roots", params={"q": "ТочноНеСуществующееИмя999"})
            assert empty.status_code == 200
            em = empty.json()
            assert em["mode"] == "search"
            assert em["items"] == []
            assert em["total"] == 0
            assert em["has_more"] is False

            # DATA / SQL: SQLi string and special characters execute safely
            sqli = client.get("/api/v1/admin/referral/roots", params={"q": "'; DROP TABLE referral; --"})
            assert sqli.status_code == 200
            assert sqli.json()["items"] == []
            assert sqli.json()["total_referral_users"] == 4
    finally:
        with psycopg.connect(dsn) as conn:
            _cleanup_ids(conn, all_ids)
            conn.commit()


def test_admin_referral_roots_security() -> None:
    """SEC: unauthenticated -> 401, non-admin -> 403 on admin roots and foreign tree."""
    dsn = _test_dsn()
    regular_user_id = 990000991201
    other_user_id = 990000991202
    all_ids = [regular_user_id, other_user_id]

    with psycopg.connect(dsn) as conn:
        _seed_user(conn, regular_user_id, "Обычный Юзер", rights="user")
        _seed_user(conn, other_user_id, "Чужой Юзер", rights="user")
        conn.execute(
            """
            INSERT INTO referral (user_id, link, referrer_id, points, group_points, sop, status, balance)
            VALUES (%s, %s, %s, 10, 0, 10, 'ASSISTANT', 0),
                   (%s, %s, %s, 20, 0, 20, 'ASSISTANT', 0)
            ON CONFLICT (user_id) DO NOTHING
            """,
            (
                regular_user_id, str(regular_user_id), regular_user_id,
                other_user_id, str(other_user_id), other_user_id,
            ),
        )
        conn.commit()

    try:
        app = create_app(DatabasePool(dsn))
        with TestClient(app, base_url="https://testserver") as client:
            # Unauthenticated -> 401
            assert client.get("/api/v1/admin/referral/roots").status_code == 401

            # Authenticated non-admin -> 403
            _login(client, regular_user_id)
            assert client.get("/api/v1/admin/referral/roots").status_code == 403
            assert client.get("/api/v1/referral/tree", params={"user_id": other_user_id}).status_code == 403
    finally:
        with psycopg.connect(dsn) as conn:
            _cleanup_ids(conn, all_ids)
            conn.commit()
