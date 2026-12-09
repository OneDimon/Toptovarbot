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


def test_referral_summary_and_tree_chain() -> None:
    dsn = _test_dsn()
    sponsor_id = 990000881001
    direct_active_id = 990000881002
    direct_idle_id = 990000881003
    level2_id = 990000881004

    with psycopg.connect(dsn) as conn:
        _seed_rank_config(conn)
        _seed_user(conn, sponsor_id, "Спонсор Тест")
        _seed_user(conn, direct_active_id, "Прямой Активный")
        _seed_user(conn, direct_idle_id, "Прямой Неактивный")
        _seed_user(conn, level2_id, "Уровень Два")

        conn.execute(
            "DELETE FROM referral WHERE user_id = ANY(%s)",
            ([sponsor_id, direct_active_id, direct_idle_id, level2_id],),
        )
        conn.execute(
            """
            INSERT INTO referral (user_id, link, referrer_id, points, group_points, sop, status, last_status, balance, potential_status)
            VALUES
                (%s, %s, %s, 30, 120, 180, 'STAR_1', 'ASSISTANT', 50, 'STAR_2'),
                (%s, %s, %s, 20, 40, 60, 'STAR_1', 'ASSISTANT', 10, 'STAR_1'),
                (%s, %s, %s, 0, 0, 0, 'ASSISTANT', NULL, 0, NULL),
                (%s, %s, %s, 15, 0, 15, 'ASSISTANT', NULL, 5, NULL)
            """,
            (
                sponsor_id, str(sponsor_id), sponsor_id,
                direct_active_id, str(direct_active_id), sponsor_id,
                direct_idle_id, str(direct_idle_id), sponsor_id,
                level2_id, str(level2_id), direct_active_id,
            ),
        )
        conn.commit()

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, sponsor_id)

        me_resp = client.get("/api/v1/referral/me")
        assert me_resp.status_code == 200, me_resp.text
        me = me_resp.json()
        assert me["user_id"] == sponsor_id
        assert me["has_referral_record"] is True
        assert me["status"] == "STAR_1"
        assert me["last_status"] == "ASSISTANT"
        assert me["potential_status"] == "STAR_2"
        assert me["balance"] == 50
        assert me["points"] == 30
        assert me["group_points"] == 120
        assert me["sop"] == 180
        assert me["total_direct"] == 2
        assert me["active_direct"] == 1
        assert me["inactive_direct"] == 1
        assert me["next_rank"]["rank_name"] == "STAR_2"
        assert me["next_rank"]["min_nso"] == 300
        assert me["next_rank"]["nso_remaining"] == 120
        assert f"start={sponsor_id}" in me["invite_link"]

        direct_by_id = {item["user_id"]: item for item in me["direct_referrals"]}
        assert set(direct_by_id.keys()) == {direct_active_id, direct_idle_id}
        assert direct_by_id[direct_active_id]["active"] is True
        assert direct_by_id[direct_active_id]["points"] == 20
        assert direct_by_id[direct_idle_id]["active"] is False

        tree_resp = client.get(f"/api/v1/referral/tree?user_id={sponsor_id}")
        assert tree_resp.status_code == 200, tree_resp.text
        tree_body = tree_resp.json()
        assert tree_body["root_user_id"] == sponsor_id
        assert tree_body["total_nodes"] == 4
        assert tree_body["max_depth"] == 2
        root_node = tree_body["tree"][0]
        assert root_node["user_id"] == sponsor_id
        assert len(root_node["children"]) == 2
        active_child = next(c for c in root_node["children"] if c["user_id"] == direct_active_id)
        assert len(active_child["children"]) == 1
        assert active_child["children"][0]["user_id"] == level2_id

        raw_text = tree_resp.text.lower()
        assert "tfone" not in raw_text
        assert "79990001122" not in raw_text
        assert "contacts" not in raw_text


def test_referral_empty_tree() -> None:
    dsn = _test_dsn()
    lonely_id = 990000881005
    with psycopg.connect(dsn) as conn:
        _seed_user(conn, lonely_id, "Без Дерева")
        conn.execute("DELETE FROM referral WHERE user_id = %s", (lonely_id,))
        conn.commit()

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, lonely_id)

        me_resp = client.get("/api/v1/referral/me")
        assert me_resp.status_code == 200, me_resp.text
        me = me_resp.json()
        assert me["has_referral_record"] is False
        assert me["status"] == "ASSISTANT"
        assert me["points"] == 0
        assert me["total_direct"] == 0
        assert me["direct_referrals"] == []
        assert f"start={lonely_id}" in me["invite_link"]

        tree_resp = client.get("/api/v1/referral/tree")
        assert tree_resp.status_code == 200, tree_resp.text
        tree_body = tree_resp.json()
        assert tree_body["total_nodes"] == 1
        assert tree_body["max_depth"] == 0
        assert tree_body["tree"][0]["children"] == []


def test_referral_tree_forbidden_for_other_user_and_allowed_for_admin() -> None:
    dsn = _test_dsn()
    sponsor_id = 990000881001
    stranger_id = 990000881006
    admin_id = 990000881007

    with psycopg.connect(dsn) as conn:
        _seed_user(conn, stranger_id, "Посторонний", rights="user")
        _seed_user(conn, admin_id, "Админ Реф", rights="admin")
        conn.commit()

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, stranger_id)
        forbidden_resp = client.get(f"/api/v1/referral/tree?user_id={sponsor_id}")
        assert forbidden_resp.status_code == 403, forbidden_resp.text
        assert "Спонсор Тест" not in forbidden_resp.text

        _login(client, admin_id)
        admin_resp = client.get(f"/api/v1/referral/tree?user_id={sponsor_id}")
        assert admin_resp.status_code == 200, admin_resp.text
        assert admin_resp.json()["root_user_id"] == sponsor_id
