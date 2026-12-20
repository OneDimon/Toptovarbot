from __future__ import annotations

from decimal import Decimal
import os
import random
import uuid

from fastapi.testclient import TestClient
import httpx
import psycopg
from psycopg.rows import dict_row
import pytest

from core.app import create_app
from core.db import DatabasePool
from core.devtools.sign_init_data import build_init_data
from core.migrate import apply_migrations
from core.referral.coral_rules import (
    RANK_ORDER,
    RANK_SPECS,
    calculate_coral_period,
    compute_sgo,
)
from core.referral.monthly import run_monthly_referral_calculation
from services.worker.outbox import OutboxWorker


BOT_TOKEN = "test-bot-token"
UID_BASE = 990000950000
UID_MAX = 990000959999


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    os.environ.setdefault("BOT_TOKEN", BOT_TOKEN)
    apply_migrations(_test_dsn())


def _restore_coral_rank_config(conn: psycopg.Connection) -> None:
    """Restore full Coral v.11.1 rank_config (in case legacy tests overrode STAR_2/STAR_3)."""
    for spec in RANK_SPECS.values():
        conn.execute(
            """
            INSERT INTO rank_config (
                rank_name, sort_order, min_nso, min_lo_month, min_lgo_month,
                subscription_cost, discount_lo_pct, discount_go_min_pct, discount_go_max_pct,
                min_director_branches, min_master_branches, min_directors_in_gens,
                directors_gen_depth, alt_directors_in_gens, alt_min_sop,
                requires_50_50_rule, super_bonus_pct, infinity_bonus_pct,
                is_director_rank, is_master_rank
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (rank_name) DO UPDATE SET
                sort_order = EXCLUDED.sort_order,
                min_nso = EXCLUDED.min_nso,
                min_lo_month = EXCLUDED.min_lo_month,
                min_lgo_month = EXCLUDED.min_lgo_month,
                subscription_cost = EXCLUDED.subscription_cost,
                discount_lo_pct = EXCLUDED.discount_lo_pct,
                discount_go_min_pct = EXCLUDED.discount_go_min_pct,
                discount_go_max_pct = EXCLUDED.discount_go_max_pct,
                min_director_branches = EXCLUDED.min_director_branches,
                min_master_branches = EXCLUDED.min_master_branches,
                min_directors_in_gens = EXCLUDED.min_directors_in_gens,
                directors_gen_depth = EXCLUDED.directors_gen_depth,
                alt_directors_in_gens = EXCLUDED.alt_directors_in_gens,
                alt_min_sop = EXCLUDED.alt_min_sop,
                requires_50_50_rule = EXCLUDED.requires_50_50_rule,
                super_bonus_pct = EXCLUDED.super_bonus_pct,
                infinity_bonus_pct = EXCLUDED.infinity_bonus_pct,
                is_director_rank = EXCLUDED.is_director_rank,
                is_master_rank = EXCLUDED.is_master_rank
            """,
            (
                spec.rank_name,
                spec.sort_order,
                spec.min_nso,
                spec.min_lo_month,
                spec.min_lgo_month,
                spec.subscription_cost,
                spec.discount_lo_pct,
                spec.discount_go_min_pct,
                spec.discount_go_max_pct,
                spec.min_director_branches,
                spec.min_master_branches,
                spec.min_directors_in_gens,
                spec.directors_gen_depth,
                spec.alt_directors_in_gens,
                spec.alt_min_sop,
                spec.requires_50_50_rule,
                spec.super_bonus_pct,
                spec.infinity_bonus_pct,
                spec.is_director_rank,
                spec.is_master_rank,
            ),
        )


def _cleanup_range(conn: psycopg.Connection, start_uid: int, end_uid: int) -> None:
    conn.execute("DELETE FROM referral_monthly_snapshots WHERE user_id BETWEEN %s AND %s", (start_uid, end_uid))
    conn.execute("DELETE FROM user_notifications WHERE user_id BETWEEN %s AND %s", (start_uid, end_uid))
    conn.execute(
        "DELETE FROM core_outbox WHERE (payload->>'user_id')::bigint BETWEEN %s AND %s",
        (start_uid, end_uid),
    )
    conn.execute("DELETE FROM coin_transactions WHERE user_id BETWEEN %s AND %s", (start_uid, end_uid))
    conn.execute("DELETE FROM coins_wallet WHERE user_id BETWEEN %s AND %s", (start_uid, end_uid))
    conn.execute("DELETE FROM referral WHERE user_id BETWEEN %s AND %s", (start_uid, end_uid))
    conn.execute("DELETE FROM users WHERE user_id BETWEEN %s AND %s", (start_uid, end_uid))


def _seed_db_user(
    conn: psycopg.Connection,
    user_id: int,
    *,
    name: str | None = None,
    referrer_id: int | None = None,
    points: int = 0,
    group_points: int = 0,
    sop: int = 0,
    nso: int = 0,
    lgo: int = 0,
    sgo: int = 0,
    status: str = "ASSISTANT",
    locked_min_rank: str = "ASSISTANT",
    coins_balance: float = 0.0,
) -> None:
    conn.execute(
        """
        INSERT INTO users (user_id, name, offerta, tfone, city, rights, subscription, date_end_subscription)
        VALUES (%s, %s, TRUE, '+79990001122', 'Москва', 'user', FALSE, NULL)
        ON CONFLICT (user_id) DO UPDATE SET
            name = EXCLUDED.name,
            subscription = FALSE,
            date_end_subscription = NULL
        """,
        (user_id, name or f"CoralUser {user_id}"),
    )
    conn.execute(
        """
        INSERT INTO coins_wallet (user_id, coins_balance)
        VALUES (%s, %s)
        ON CONFLICT (user_id) DO UPDATE SET coins_balance = EXCLUDED.coins_balance
        """,
        (user_id, coins_balance),
    )
    conn.execute(
        """
        INSERT INTO referral (
            user_id, link, referrer_id, points, group_points, sop, nso, lgo, sgo,
            status, last_status, potential_status, locked_min_rank, rank_history,
            was_director_prev_month, ever_director, balance
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, '[]'::jsonb, FALSE, FALSE, 0)
        """,
        (
            user_id,
            str(user_id),
            referrer_id if referrer_id is not None else user_id,
            points,
            group_points,
            sop,
            nso,
            lgo,
            sgo,
            status,
            status,
            status,
            locked_min_rank,
        ),
    )


def _login(client: TestClient, user_id: int) -> dict[str, str]:
    init_data = build_init_data(user_id=user_id, bot_token=BOT_TOKEN)
    resp = client.post("/api/v1/auth/telegram-webapp", json={"init_data": init_data})
    assert resp.status_code == 200, resp.text
    csrf = client.cookies.get("tt_csrf", "")
    return {"X-TT-CSRF": csrf, "Origin": "https://testserver"}


def _node(
    uid: int,
    ref: int | None = None,
    *,
    lo: int = 0,
    nso: int = 0,
    prev_rank: str = "ASSISTANT",
    locked_min_rank: str = "ASSISTANT",
    rank_history: list[str] | None = None,
    was_director_prev_month: bool = False,
    ever_director: bool = False,
    name: str | None = None,
) -> dict:
    return {
        "user_id": uid,
        "referrer_id": ref,
        "lo": lo,
        "nso": nso,
        "prev_rank": prev_rank,
        "locked_min_rank": locked_min_rank,
        "rank_history": rank_history or [],
        "was_director_prev_month": was_director_prev_month,
        "ever_director": ever_director,
        "name": name or f"User_{uid}",
    }


def _make_director_branch(
    start_uid: int,
    parent_uid: int,
    *,
    num_directors: int,
    dir_lgo: int = 500,
    make_master_head: bool = False,
    extra_master_children: int = 0,
) -> tuple[list[dict], int]:
    """Helper building a valid director/master subtree attached to parent_uid."""
    nodes: list[dict] = []
    uid = start_uid

    if make_master_head:
        # BRONZE_MASTER requires 5 dir branches and 24 dirs in gens 1..6 (or 16 + 19200 SOP)
        head_uid = uid
        uid += 1
        nodes.append(
            _node(
                head_uid,
                parent_uid,
                lo=dir_lgo,
                nso=5000,
                was_director_prev_month=True,
                ever_director=True,
            )
        )
        # 5 direct branches under head_uid: 4 branches with 5 stacked dirs, 1 branch with 4 stacked dirs => 24 dirs
        counts = [5, 5, 5, 5, 4]
        for b_idx, cnt in enumerate(counts):
            prev = head_uid
            for j in range(cnt):
                d_uid = uid
                uid += 1
                nodes.append(
                    _node(
                        d_uid,
                        prev,
                        lo=500,
                        nso=4000,
                        was_director_prev_month=True,
                        ever_director=True,
                    )
                )
                prev = d_uid
                if b_idx == 0 and j == 0 and extra_master_children > 0:
                    # Optionally nest another master subtree inside the same branch
                    for _ in range(extra_master_children):
                        sub_nodes, uid = _make_director_branch(
                            uid,
                            d_uid,
                            num_directors=1,
                            dir_lgo=500,
                            make_master_head=True,
                        )
                        nodes.extend(sub_nodes)
        return nodes, uid

    prev = parent_uid
    for _ in range(num_directors):
        d_uid = uid
        uid += 1
        nodes.append(
            _node(
                d_uid,
                prev,
                lo=dir_lgo,
                nso=4000,
                was_director_prev_month=True,
                ever_director=True,
            )
        )
        prev = d_uid
    return nodes, uid


# ---------------------------------------------------------------------------
# TC-6.1 (POS + BND + DATA): Part 1 bamboo 50 users <= 20% + NSO persistence
# ---------------------------------------------------------------------------
def test_tc_6_1_part1_bamboo_50_anti_deficit_and_db_nso_persistence() -> None:
    nodes: list[dict] = []
    for i in range(1, 51):
        # Mix STAR_1 (nso<1000), STAR_2 (nso=1200), STAR_3 (nso=2500), never reaching DIRECTOR (nso<3000)
        if i <= 15:
            nso = 2500
        elif i <= 35:
            nso = 1200
        else:
            nso = 200
        nodes.append(_node(i, None if i == 1 else i - 1, lo=40, nso=nso))

    calc = calculate_coral_period(nodes)
    assert calc["total_lo"] == 2000
    assert calc["total_bonus"] <= Decimal("0.20") * Decimal(calc["total_lo"])
    assert calc["total_bonus"] > Decimal("0.00")
    assert calc["results"][1]["new_rank"] == "STAR_3"
    assert calc["results"][20]["new_rank"] == "STAR_2"
    assert calc["results"][50]["new_rank"] == "STAR_1"
    # Total Part 1 payout on a uniform STAR_3 top + STAR_2/STAR_1 chain cannot exceed 15% (<= 20%)
    assert calc["total_bonus"] == Decimal("300.00")

    # DB persistence check: nso must NOT reset across monthly runs while points/group_points/lgo/sgo/sop DO reset
    dsn = _test_dsn()
    root_uid = UID_BASE + 1
    mid_uid = UID_BASE + 2
    leaf_uid = UID_BASE + 3
    pk1 = f"tc61-m1-{uuid.uuid4().hex[:8]}"
    pk2 = f"tc61-m2-{uuid.uuid4().hex[:8]}"

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        _restore_coral_rank_config(conn)
        _cleanup_range(conn, root_uid, leaf_uid)
        _seed_db_user(conn, root_uid, referrer_id=root_uid, points=40, group_points=120, sop=120, nso=2400, lgo=120)
        _seed_db_user(conn, mid_uid, referrer_id=root_uid, points=40, group_points=80, sop=80, nso=1100, lgo=80)
        _seed_db_user(conn, leaf_uid, referrer_id=mid_uid, points=40, group_points=40, sop=40, nso=200, lgo=40)
        conn.commit()

        run_monthly_referral_calculation(conn, period_key=pk1)
        conn.commit()

        rows_m1 = conn.execute(
            "SELECT user_id, points, group_points, lgo, sgo, sop, nso, status FROM referral WHERE user_id = ANY(%s) ORDER BY user_id",
            ([root_uid, mid_uid, leaf_uid],),
        ).fetchall()
        assert [r["nso"] for r in rows_m1] == [2400, 1100, 200]
        for r in rows_m1:
            assert r["points"] == 0
            assert r["group_points"] == 0
            assert r["lgo"] == 0
            assert r["sgo"] == 0
            assert r["sop"] == 0
        assert [r["status"] for r in rows_m1] == ["STAR_3", "STAR_2", "STAR_1"]

        # Simulate month 2 accumulation (e.g. +100 NSO and +40 LO) and run month 2
        conn.execute(
            "UPDATE referral SET points = 40, group_points = 40, sop = 40, nso = nso + 100 WHERE user_id = %s",
            (root_uid,),
        )
        conn.commit()
        run_monthly_referral_calculation(conn, period_key=pk2)
        conn.commit()

        root_m2 = conn.execute(
            "SELECT points, group_points, lgo, sgo, sop, nso FROM referral WHERE user_id = %s",
            (root_uid,),
        ).fetchone()
        assert root_m2["nso"] == 2500
        assert root_m2["points"] == 0
        assert root_m2["group_points"] == 0
        assert root_m2["lgo"] == 0
        assert root_m2["sgo"] == 0
        assert root_m2["sop"] == 0


# ---------------------------------------------------------------------------
# TC-6.2 (POS + BND): Part 2 qualification, Rule *, Rule **, Rule 8, PM/SM LGO 0
# ---------------------------------------------------------------------------
def test_tc_6_2_part2_qualification_rule_star_double_star_rule8_and_platinum_exempt() -> None:
    # 1) Rule * (50/50 strong branch cap) for DIAMOND_DIRECTOR (4 branches, 12 dirs in gens 1..5)
    # Skewed: branch 1 has 9 dirs within depth 2 (head + 8 direct kids, SOP 4500), branches 2..4 have 1 dir each (SOP 500 each)
    # Total 12 dirs, total SOP 6000 (<9600), (12 - 9) * 2 = 6 < 12 => fails DIAMOND_DIRECTOR, lands on EMERALD_DIRECTOR
    skew_nodes: list[dict] = [_node(1, None, lo=500, nso=5000, was_director_prev_month=True, ever_director=True)]
    uid = 2
    b1_head = uid
    uid += 1
    skew_nodes.append(_node(b1_head, 1, lo=500, nso=4000, was_director_prev_month=True, ever_director=True))
    for _ in range(8):
        skew_nodes.append(_node(uid, b1_head, lo=500, nso=4000, was_director_prev_month=True, ever_director=True))
        uid += 1
    for _ in range(3):
        skew_nodes.append(_node(uid, 1, lo=500, nso=4000, was_director_prev_month=True, ever_director=True))
        uid += 1
    skew_res = calculate_coral_period(skew_nodes)
    assert skew_res["results"][1]["new_rank"] == "EMERALD_DIRECTOR"

    # Balanced: 5 + 3 + 2 + 2 = 12 dirs (all within depth 5) => (12 - 5) * 2 = 14 >= 12 => qualifies DIAMOND_DIRECTOR!
    bal_nodes: list[dict] = [_node(1, None, lo=500, nso=5000, was_director_prev_month=True, ever_director=True)]
    uid = 2
    for cnt in (5, 3, 2, 2):
        sub, uid = _make_director_branch(uid, 1, num_directors=cnt, dir_lgo=500)
        bal_nodes.extend(sub)
    bal_res = calculate_coral_period(bal_nodes)
    assert bal_res["results"][1]["new_rank"] == "DIAMOND_DIRECTOR"

    # 2) Rule **: multiple masters in ONE branch count as ONLY 1 master branch
    # Root has 7 director branches: Branch 1 has a BRONZE_MASTER + 2 nested BRONZE_MASTERs in same branch (3 masters in 1 branch),
    # Branches 2..7 have 1 DIRECTOR each => mast_branches == 1 (NOT 3), so GOLD_MASTER (needs 3 master branches) is DENIED!
    r2_nodes: list[dict] = [_node(1, None, lo=500, nso=10000, was_director_prev_month=True, ever_director=True)]
    uid = 2
    m_sub, uid = _make_director_branch(uid, 1, num_directors=1, make_master_head=True, extra_master_children=2)
    r2_nodes.extend(m_sub)
    for _ in range(6):
        d_sub, uid = _make_director_branch(uid, 1, num_directors=1, dir_lgo=500)
        r2_nodes.extend(d_sub)
    r2_res = calculate_coral_period(r2_nodes)
    assert r2_res["results"][1]["dir_branches"] == 7
    assert r2_res["results"][1]["master_branches"] == 1
    assert r2_res["results"][1]["new_rank"] != "GOLD_MASTER"

    # When 3 SEPARATE branches each have a master => mast_branches == 3 => qualifies GOLD_MASTER!
    gm_nodes: list[dict] = [_node(1, None, lo=500, nso=10000, was_director_prev_month=True, ever_director=True)]
    uid = 2
    for _ in range(3):
        m_sub, uid = _make_director_branch(uid, 1, num_directors=1, make_master_head=True)
        gm_nodes.extend(m_sub)
    for _ in range(4):
        d_sub, uid = _make_director_branch(uid, 1, num_directors=1, dir_lgo=500)
        gm_nodes.extend(d_sub)
    gm_res = calculate_coral_period(gm_nodes)
    assert gm_res["results"][1]["master_branches"] == 3
    assert gm_res["results"][1]["new_rank"] == "GOLD_MASTER"

    # 3) Rule 8: closed director (was_director_prev_month=True) with LGO=70 (<500) is exempt from LGO 500
    # if a NEW open director (ever_director=False) appears in gen 1
    rule8_nodes = [
        _node(1, None, lo=70, nso=3000, was_director_prev_month=True, ever_director=True),
        _node(2, 1, lo=500, nso=3000, was_director_prev_month=False, ever_director=False),
    ]
    rule8_res = calculate_coral_period(rule8_nodes)
    assert rule8_res["results"][1]["lgo"] == 70
    assert rule8_res["results"][1]["new_rank"] == "SILVER_DIRECTOR"

    # Without a new open director (ever_director=True on child) and LGO=70 (<500), root drops to STAR_3
    no_rule8_nodes = [
        _node(1, None, lo=70, nso=3000, was_director_prev_month=True, ever_director=True),
        _node(2, 1, lo=500, nso=3000, was_director_prev_month=True, ever_director=True),
    ]
    no_rule8_res = calculate_coral_period(no_rule8_nodes)
    assert no_rule8_res["results"][1]["new_rank"] == "STAR_3"

    # 4) PLATINUM_MASTER and STAR_MASTER are exempt from LGO 500 (lo=100, lgo=100 < 500 still qualifies!)
    pm_nodes: list[dict] = [_node(1, None, lo=100, nso=10000, was_director_prev_month=False, ever_director=True)]
    uid = 2
    for _ in range(6):
        m_sub, uid = _make_director_branch(uid, 1, num_directors=1, make_master_head=True)
        pm_nodes.extend(m_sub)
    d_sub, uid = _make_director_branch(uid, 1, num_directors=1, dir_lgo=500)
    pm_nodes.extend(d_sub)
    pm_res = calculate_coral_period(pm_nodes)
    assert pm_res["results"][1]["lgo"] == 100
    assert pm_res["results"][1]["new_rank"] == "PLATINUM_MASTER"

    sm_nodes: list[dict] = [_node(1, None, lo=100, nso=10000, was_director_prev_month=False, ever_director=True)]
    uid = 2
    for _ in range(10):
        m_sub, uid = _make_director_branch(uid, 1, num_directors=1, make_master_head=True)
        sm_nodes.extend(m_sub)
    sm_res = calculate_coral_period(sm_nodes)
    assert sm_res["results"][1]["lgo"] == 100
    assert sm_res["results"][1]["new_rank"] == "STAR_MASTER"


# ---------------------------------------------------------------------------
# TC-6.3 (POS + BND): LGO/SGO, Super-Bonus, Gens 1..6, Infinity Bonus 2..inf
# ---------------------------------------------------------------------------
def test_tc_6_3_lgo_sgo_super_bonus_generations_and_infinity_bonus() -> None:
    assert compute_sgo(550) == 0
    assert compute_sgo(900) == 300
    assert compute_sgo(1500) == 600

    # Super-bonus ***:
    # A) New DIRECTOR (ever_director=False) with LGO=900 (LO=100 + child non-dir 800) => SGO=300 => 25% = 75.00
    new_dir = calculate_coral_period([
        _node(1, None, lo=100, nso=3000, ever_director=False, was_director_prev_month=False),
        _node(2, 1, lo=800, nso=0),
    ])
    assert new_dir["results"][1]["lgo"] == 900
    assert new_dir["results"][1]["sgo"] == 300
    assert new_dir["results"][1]["bonus_super"] == Decimal("75.00")

    # B) GOLD_DIRECTOR with was_director_prev_month=True and LGO=1500 => SGO=600 => 20% = 120.00
    gd_ok_nodes = [
        _node(1, None, lo=1500, nso=5000, was_director_prev_month=True, ever_director=True),
        _node(2, 1, lo=500, nso=4000, was_director_prev_month=True, ever_director=True),
        _node(3, 2, lo=500, nso=4000, was_director_prev_month=True, ever_director=True),
        _node(4, 1, lo=500, nso=4000, was_director_prev_month=True, ever_director=True),
    ]
    gd_ok = calculate_coral_period(gd_ok_nodes)
    assert gd_ok["results"][1]["new_rank"] == "GOLD_DIRECTOR"
    assert gd_ok["results"][1]["sgo"] == 600
    assert gd_ok["results"][1]["bonus_super"] == Decimal("120.00")

    # C) GOLD_DIRECTOR with was_director_prev_month=False and ever_director=True => NO Super-Bonus (0.00)
    gd_no_nodes = [dict(n) for n in gd_ok_nodes]
    gd_no_nodes[0]["was_director_prev_month"] = False
    gd_no = calculate_coral_period(gd_no_nodes)
    assert gd_no["results"][1]["new_rank"] == "GOLD_DIRECTOR"
    assert gd_no["results"][1]["bonus_super"] == Decimal("0.00")

    # Generations 1..6 + Infinity Bonus 2..inf on STAR_MASTER (gen1=15/15, gen2=7/5, gen3..5=5/3, gen6=4/2; inf=7%)
    sm_nodes: list[dict] = [_node(1, None, lo=500, nso=10000, was_director_prev_month=True, ever_director=True)]
    uid = 2
    for _ in range(10):
        m_sub, uid = _make_director_branch(uid, 1, num_directors=1, make_master_head=True)
        sm_nodes.extend(m_sub)
    sm_res = calculate_coral_period(sm_nodes)
    # Every master branch has BRONZE_MASTER (gen1, inf=3%) -> 5 directors (gen2, inf=0%) -> 4 directors (gen3..6, inf=0%)
    assert sm_res["results"][1]["new_rank"] == "STAR_MASTER"
    assert sm_res["results"][1]["bonus_generations"] > Decimal("0.00")
    assert sm_res["results"][1]["bonus_infinity"] > Decimal("0.00")

    # Differential Infinity Bonus 2..inf: equal-rank DIAMOND_DIRECTOR (1% vs 1% => 0% diff!)
    # sub1_head has 12 dirs (Branch A: d1->d2->d3->d4 + 2 children at d4 = 6 dirs; Branches B,C,D = 2 dirs each => DIAMOND_DIRECTOR)
    # Root(1) sees 1 + 4 + 2 + 2 + 2 = 11 dirs from sub1_head in gens 1..5, plus 2+2+2 = 6 in other 3 branches => 17 (<18) => DIAMOND_DIRECTOR!
    dd_equal_nodes = [_node(1, None, lo=500, nso=10000, was_director_prev_month=True, ever_director=True)]
    uid = 2
    sub1_head = uid
    uid += 1
    dd_equal_nodes.append(_node(sub1_head, 1, lo=500, nso=10000, was_director_prev_month=True, ever_director=True))
    branch_a, uid = _make_director_branch(uid, sub1_head, num_directors=4, dir_lgo=500)
    dd_equal_nodes.extend(branch_a)
    d4_uid = branch_a[-1]["user_id"]
    dd_equal_nodes.append(_node(uid, d4_uid, lo=500, nso=4000, was_director_prev_month=True, ever_director=True))
    uid += 1
    dd_equal_nodes.append(_node(uid, d4_uid, lo=500, nso=4000, was_director_prev_month=True, ever_director=True))
    uid += 1
    for _ in range(3):
        s_sub, uid = _make_director_branch(uid, sub1_head, num_directors=2, dir_lgo=500)
        dd_equal_nodes.extend(s_sub)
    for _ in range(3):
        s_sub, uid = _make_director_branch(uid, 1, num_directors=2, dir_lgo=500)
        dd_equal_nodes.extend(s_sub)

    dd_equal_res = calculate_coral_period(dd_equal_nodes)
    assert dd_equal_res["results"][1]["new_rank"] == "DIAMOND_DIRECTOR"
    assert dd_equal_res["results"][sub1_head]["new_rank"] == "DIAMOND_DIRECTOR"
    # sub1_head (1%) gets 1% * 500 * 8 (gens 2..5 of its 4 branches) = 40.00
    assert dd_equal_res["results"][sub1_head]["bonus_infinity"] == Decimal("40.00")
    # Root(1) gets 0% from sub1_head's subtree (equal rank 1% - 1% = 0%), and 1% * 500 * 3 (gen 2 of its 3 other branches) = 15.00
    assert dd_equal_res["results"][1]["bonus_infinity"] == Decimal("15.00")

    # Verify exact Gen 1..6 rates with LGO=900 (lgo_base=600, sgo=300) on a clean STAR_MASTER with 10 minimal masters + 1 clean 6-gen chain
    # Wait: even simpler, test SILVER_DIRECTOR (gen1=9/9, gen2=7/5) on a 2-gen chain of LGO=900 (SGO=300):
    # Gen1=900 (600*9% + 300*9% = 54 + 27 = 81.00), Gen2=900 (600*7% + 300*5% = 42 + 15 = 57.00) => 138.00!
    sd_gen_nodes = [
        _node(1, None, lo=500, nso=4000, was_director_prev_month=True, ever_director=True),
        _node(2, 1, lo=900, nso=4000, was_director_prev_month=True, ever_director=True),
        _node(3, 2, lo=900, nso=4000, was_director_prev_month=True, ever_director=True),
    ]
    sd_gen_res = calculate_coral_period(sd_gen_nodes)
    assert sd_gen_res["results"][1]["new_rank"] == "SILVER_DIRECTOR"
    assert sd_gen_res["results"][1]["bonus_generations"] == Decimal("138.00")


# ---------------------------------------------------------------------------
# TC-6.4 (POS + NEG + BND): Downgrade after 2 months, 3-month locked rank, unpaid = 0
# ---------------------------------------------------------------------------
def test_tc_6_4_downgrade_locked_min_rank_3_months_and_unpaid_zero_payout() -> None:
    # A) Held GOLD_DIRECTOR only 2 months, then fails in month 3 -> downgrades to STAR_3 (locked stays ASSISTANT)
    m3_fail = calculate_coral_period([
        _node(
            1,
            None,
            lo=40,  # < 70 (only STAR_3 LO)
            nso=3000,
            prev_rank="GOLD_DIRECTOR",
            locked_min_rank="ASSISTANT",
            rank_history=["GOLD_DIRECTOR", "GOLD_DIRECTOR"],
            was_director_prev_month=True,
            ever_director=True,
        )
    ])
    assert m3_fail["results"][1]["earned_rank"] == "STAR_3"
    # min(GOLD_DIRECTOR, GOLD_DIRECTOR, STAR_3) == STAR_3 (GOLD_DIRECTOR is NOT locked!)
    assert m3_fail["results"][1]["locked_min_rank"] == "STAR_3"
    assert m3_fail["results"][1]["new_rank"] == "STAR_3"
    assert m3_fail["results"][1]["new_rank"] == "STAR_3"

    # B) GOLD_DIRECTOR -> EMERALD_DIRECTOR -> GOLD_DIRECTOR locks GOLD_DIRECTOR forever!
    m3_lock = calculate_coral_period([
        _node(1, None, lo=500, nso=5000, prev_rank="EMERALD_DIRECTOR", locked_min_rank="ASSISTANT",
              rank_history=["GOLD_DIRECTOR", "EMERALD_DIRECTOR"], was_director_prev_month=True, ever_director=True),
        _node(2, 1, lo=500, nso=4000, was_director_prev_month=True, ever_director=True),
        _node(3, 2, lo=500, nso=4000, was_director_prev_month=True, ever_director=True),
        _node(4, 1, lo=500, nso=4000, was_director_prev_month=True, ever_director=True),
    ])
    assert m3_lock["results"][1]["earned_rank"] == "GOLD_DIRECTOR"
    assert m3_lock["results"][1]["locked_min_rank"] == "GOLD_DIRECTOR"
    assert m3_lock["results"][1]["new_rank"] == "GOLD_DIRECTOR"

    # C) Month 4: unpaid personal subscription (lo=0) -> bonus_total == 0.00, while locked_min_rank == GOLD_DIRECTOR
    m4_unpaid = calculate_coral_period([
        _node(1, None, lo=0, nso=5000, prev_rank="GOLD_DIRECTOR", locked_min_rank="GOLD_DIRECTOR",
              rank_history=m3_lock["results"][1]["rank_history"], was_director_prev_month=True, ever_director=True),
        _node(2, 1, lo=500, nso=4000, was_director_prev_month=True, ever_director=True),
    ])
    assert m4_unpaid["results"][1]["is_active"] is False
    assert m4_unpaid["results"][1]["locked_min_rank"] == "GOLD_DIRECTOR"
    assert m4_unpaid["results"][1]["new_rank"] == "GOLD_DIRECTOR"
    assert m4_unpaid["results"][1]["bonus_total"] == Decimal("0.00")


# ---------------------------------------------------------------------------
# TC-6.5 (POS + CROSS): Progressive prices 20..200 & purchase updates LO/NSO
# ---------------------------------------------------------------------------
def test_tc_6_5_progressive_subscription_prices_and_upline_nso() -> None:
    dsn = _test_dsn()
    root_uid = UID_BASE + 101
    mid_uid = UID_BASE + 102
    buyer_uid = UID_BASE + 103

    expected_prices = {
        "ASSISTANT": 20.0,
        "STAR_1": 20.0,
        "STAR_2": 25.0,
        "STAR_3": 40.0,
        "DIRECTOR": 70.0,
        "SILVER_DIRECTOR": 70.0,
        "GOLD_DIRECTOR": 80.0,
        "EMERALD_DIRECTOR": 90.0,
        "DIAMOND_DIRECTOR": 100.0,
        "DIAMOND_PLUS": 110.0,
        "BRONZE_MASTER": 120.0,
        "SILVER_MASTER": 140.0,
        "GOLD_MASTER": 160.0,
        "PLATINUM_MASTER": 180.0,
        "STAR_MASTER": 200.0,
    }

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        _restore_coral_rank_config(conn)
        _cleanup_range(conn, root_uid, buyer_uid)
        _seed_db_user(conn, root_uid, referrer_id=root_uid, status="DIRECTOR", coins_balance=0.0)
        _seed_db_user(conn, mid_uid, referrer_id=root_uid, status="STAR_2", coins_balance=0.0)
        _seed_db_user(conn, buyer_uid, referrer_id=mid_uid, status="ASSISTANT", coins_balance=500.0)
        conn.commit()

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        headers = _login(client, buyer_uid)

        # Verify /api/v1/subscriptions/me returns exact Coral v11.1 progressive price for all 15 ranks
        for rank_name in RANK_ORDER:
            with psycopg.connect(dsn) as conn:
                conn.execute(
                    "UPDATE referral SET status = %s, potential_status = %s WHERE user_id = %s",
                    (rank_name, rank_name, buyer_uid),
                )
                conn.commit()
            me_resp = client.get("/api/v1/subscriptions/me")
            assert me_resp.status_code == 200, me_resp.text
            body = me_resp.json()
            assert body["rank"] == rank_name
            assert body["month_price"] == expected_prices[rank_name]

        # Purchase 1-month subscription at GOLD_DIRECTOR (80 coins, satisfies min_lo_month=70)
        with psycopg.connect(dsn) as conn:
            conn.execute(
                "UPDATE referral SET status = 'GOLD_DIRECTOR', potential_status = 'GOLD_DIRECTOR', nso = 3000 WHERE user_id = %s",
                (buyer_uid,),
            )
            conn.commit()

        buy_resp = client.post(
            "/api/v1/subscriptions/purchase",
            json={"plan": "month", "expected_price": 80},
            headers={**headers, "Idempotency-Key": uuid.uuid4().hex},
        )
        assert buy_resp.status_code == 200, buy_resp.text
        assert buy_resp.json()["price"] == 80.0

        ref_me = client.get("/api/v1/referral/me")
        assert ref_me.status_code == 200, ref_me.text
        ref_data = ref_me.json()
        assert ref_data["points"] == 80
        assert ref_data["nso"] == 3080
        assert ref_data["is_active_month"] is True
        assert ref_data["month_subscription_cost"] == 80

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        rows = conn.execute(
            "SELECT user_id, points, group_points, sop, nso FROM referral WHERE user_id = ANY(%s) ORDER BY user_id",
            ([root_uid, mid_uid, buyer_uid],),
        ).fetchall()
        by_uid = {r["user_id"]: r for r in rows}
        assert by_uid[buyer_uid]["points"] == 80
        assert by_uid[buyer_uid]["nso"] == 3080
        assert by_uid[mid_uid]["points"] == 0
        assert by_uid[mid_uid]["group_points"] == 80
        assert by_uid[mid_uid]["nso"] == 80
        assert by_uid[root_uid]["points"] == 0
        assert by_uid[root_uid]["group_points"] == 80
        assert by_uid[root_uid]["nso"] == 80


# ---------------------------------------------------------------------------
# TC-6.6 (POS + CROSS + DATA): Dynamic compression + notifications + OutboxWorker
# ---------------------------------------------------------------------------
def test_tc_6_6_compression_notifications_and_outbox_delivery(monkeypatch) -> None:
    dsn = _test_dsn()
    top_uid = UID_BASE + 201
    mid_uid = UID_BASE + 202
    leaf_uid = UID_BASE + 203
    pk = f"tc66-{uuid.uuid4().hex[:8]}"

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        _restore_coral_rank_config(conn)
        _cleanup_range(conn, top_uid, leaf_uid)
        # top: 500 LO, 4000 NSO -> becomes SILVER_DIRECTOR via compressed leaf_uid!
        # mid: STAR_2 with LO=0 (inactive, shortfall lo_remaining=20)
        # leaf: 500 LO, 4000 NSO -> active DIRECTOR, compresses up to top's gen 1
        _seed_db_user(conn, top_uid, name="Лидер Топ", referrer_id=top_uid, points=500, group_points=1000, sop=1000, nso=4000, status="DIRECTOR")
        _seed_db_user(conn, mid_uid, name="Спящий Мид", referrer_id=top_uid, points=0, group_points=500, sop=500, nso=1200, status="STAR_2", locked_min_rank="STAR_2")
        _seed_db_user(conn, leaf_uid, name="Актив Лист", referrer_id=mid_uid, points=500, group_points=500, sop=500, nso=4000, status="DIRECTOR")
        conn.commit()

        summary = run_monthly_referral_calculation(conn, period_key=pk)
        conn.commit()

        assert summary["self_alerts_count"] >= 1
        assert summary["upline_alerts_count"] >= 1

        # Verify compression: top qualified as SILVER_DIRECTOR and earned 9% on leaf (500 * 9% = 45.00)
        top_snap = conn.execute(
            "SELECT new_rank, bonus_generations FROM referral_monthly_snapshots WHERE period_key = %s AND user_id = %s",
            (pk, top_uid),
        ).fetchone()
        assert top_snap["new_rank"] == "SILVER_DIRECTOR"
        assert Decimal(top_snap["bonus_generations"]) == Decimal("45.00")

        # Verify BOTH notification types in user_notifications
        self_notif = conn.execute(
            "SELECT title, body, payload FROM user_notifications WHERE user_id = %s AND category = 'referral' ORDER BY id DESC LIMIT 1",
            (mid_uid,),
        ).fetchone()
        assert self_notif is not None
        assert self_notif["payload"]["type"] == "inactivity"
        assert self_notif["payload"]["lo_remaining"] == 20

        upline_notif = conn.execute(
            "SELECT title, body, payload FROM user_notifications WHERE user_id = %s AND category = 'referral' ORDER BY id DESC LIMIT 1",
            (top_uid,),
        ).fetchone()
        assert upline_notif is not None
        assert upline_notif["payload"]["type"] == "upline_shortfall"
        assert upline_notif["payload"]["downline_user_id"] == mid_uid
        assert upline_notif["payload"]["lo_remaining"] == 20

        # Verify BOTH events in core_outbox and deliver via OutboxWorker with mocked httpx.Client
        outbox_rows = conn.execute(
            """
            SELECT id, event_type, payload
            FROM core_outbox
            WHERE event_type IN ('referral.inactivity_alert', 'referral.upline_alert')
              AND (payload->>'period_key') = %s
            ORDER BY id ASC
            """,
            (pk,),
        ).fetchall()
        types_found = {r["event_type"] for r in outbox_rows}
        assert types_found == {"referral.inactivity_alert", "referral.upline_alert"}

    sent: list[dict] = []

    class FakeResp:
        status_code = 200

        def json(self):
            return {"ok": True}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None, data=None, files=None):
            sent.append({"url": url, "json": json})
            return FakeResp()

    monkeypatch.setattr(httpx, "Client", FakeClient)
    worker = OutboxWorker(bot_token="123:test-token")

    for ev in outbox_rows:
        st, err = worker.deliver_event(ev)
        assert (st, err) == ("published", None)

    assert len(sent) == len(outbox_rows)
    delivered_chats = {call["json"]["chat_id"] for call in sent}
    assert mid_uid in delivered_chats
    assert top_uid in delivered_chats

    # Negative check: missing user_id fails cleanly
    bad_st, bad_err = worker.deliver_event({"event_type": "referral.upline_alert", "payload": {"title": "t"}})
    assert bad_st == "failed"
    assert bad_err is not None


# ---------------------------------------------------------------------------
# TC-6.7 (CONC / IDEMP / BND): 1,500+ users x 12 months <= 78% + DB idempotency
# ---------------------------------------------------------------------------
def test_tc_6_7_stress_1500_users_12_months_and_db_idempotency() -> None:
    rng = random.Random(20261220)
    num_users = 1550
    base_state: list[dict] = []

    for i in range(1, num_users + 1):
        if i == 1:
            ref = None
        elif i <= 15:
            ref = 1
        elif i <= 120:
            ref = rng.randint(2, 15)
        else:
            ref = rng.randint(1, i - 1)
        base_state.append({
            "user_id": i,
            "referrer_id": ref,
            "nso": rng.choice([0, 500, 1500, 3500, 5000]),
            "prev_rank": "ASSISTANT",
            "locked_min_rank": "ASSISTANT",
            "rank_history": [],
            "was_director_prev_month": False,
            "ever_director": False,
            "name": f"Stress_{i}",
        })

    for month in range(1, 13):
        month_nodes: list[dict] = []
        for st in base_state:
            lo = rng.choice([0, 20, 40, 70, 100, 250, 500, 900])
            st["nso"] += lo
            month_nodes.append({
                "user_id": st["user_id"],
                "referrer_id": st["referrer_id"],
                "lo": lo,
                "nso": st["nso"],
                "prev_rank": st["prev_rank"],
                "locked_min_rank": st["locked_min_rank"],
                "rank_history": list(st["rank_history"]),
                "was_director_prev_month": st["was_director_prev_month"],
                "ever_director": st["ever_director"],
                "name": st["name"],
            })

        calc = calculate_coral_period(month_nodes)
        total_lo = calc["total_lo"]
        total_bonus = calc["total_bonus"]
        assert total_lo > 0, f"Month {month} total_lo must be positive"
        assert total_bonus <= Decimal("0.78") * Decimal(total_lo), (
            f"Month {month}: bonus {total_bonus} exceeded 78% of {total_lo}"
        )

        results = calc["results"]
        for st in base_state:
            r = results[st["user_id"]]
            st["prev_rank"] = r["new_rank"]
            st["locked_min_rank"] = r["locked_min_rank"]
            st["rank_history"] = r["rank_history"]
            st["was_director_prev_month"] = r["next_was_director_prev_month"]
            st["ever_director"] = r["next_ever_director"]

    # DB idempotency on repeated run_monthly_referral_calculation(period_key)
    dsn = _test_dsn()
    u1 = UID_BASE + 301
    u2 = UID_BASE + 302
    pk = f"tc67-idem-{uuid.uuid4().hex[:8]}"

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        _restore_coral_rank_config(conn)
        _cleanup_range(conn, u1, u2)
        _seed_db_user(conn, u1, referrer_id=u1, points=500, group_points=1000, sop=1000, nso=4000, status="DIRECTOR")
        _seed_db_user(conn, u2, referrer_id=u1, points=500, group_points=500, sop=500, nso=4000, status="DIRECTOR")
        conn.commit()

        r1 = run_monthly_referral_calculation(conn, period_key=pk)
        conn.commit()
        assert r1["idempotent_replay"] is False
        assert r1["total_bonus"] > 0

        bal1 = conn.execute("SELECT coins_balance FROM coins_wallet WHERE user_id = %s", (u1,)).fetchone()["coins_balance"]
        tx_cnt1 = conn.execute(
            "SELECT COUNT(*) AS cnt FROM coin_transactions WHERE user_id = ANY(%s) AND type = 'referral_bonus'",
            ([u1, u2],),
        ).fetchone()["cnt"]

        r2 = run_monthly_referral_calculation(conn, period_key=pk)
        conn.commit()
        assert r2["idempotent_replay"] is True
        assert r2["total_bonus"] == r1["total_bonus"]

        bal2 = conn.execute("SELECT coins_balance FROM coins_wallet WHERE user_id = %s", (u1,)).fetchone()["coins_balance"]
        tx_cnt2 = conn.execute(
            "SELECT COUNT(*) AS cnt FROM coin_transactions WHERE user_id = ANY(%s) AND type = 'referral_bonus'",
            ([u1, u2],),
        ).fetchone()["cnt"]
        assert bal2 == bal1
        assert tx_cnt2 == tx_cnt1


def test_simulator_script_generates_reconciled_logs(tmp_path) -> None:
    import importlib.util
    from pathlib import Path

    sim_path = Path(__file__).resolve().parents[3] / "qa" / "simulate_referral_year.py"
    spec = importlib.util.spec_from_file_location("simulate_referral_year", sim_path)
    assert spec is not None and spec.loader is not None
    sim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sim)

    out_dir = tmp_path / "sim_out"
    summary = sim.run_simulation(
        months=3,
        min_new=60,
        max_new=80,
        buy_min=0.50,
        buy_max=0.80,
        root_user_id=641074145,
        seed=42,
        out_dir=out_dir,
    )
    assert summary["reconciled"] is True
    assert summary["cum_payout"] <= summary["cum_revenue"] * Decimal("0.78")
    for fname in (
        "summary_report.md",
        "monthly_summary.csv",
        "rank_distribution.csv",
        "rank_changes.csv",
        "owner_641074145_ledger.csv",
        "owner_bonus_transfers.csv",
        "user_balances_final.csv",
        "events.jsonl",
    ):
        assert (out_dir / fname).is_file(), f"Missing {fname}"


# ---------------------------------------------------------------------------
# TOV-034 (POS / NEG / NEU / BND / SEC): /me filters+sort, lazy tree & children paging
# ---------------------------------------------------------------------------
def test_tov034_referral_me_filters_and_sorting() -> None:
    dsn = _test_dsn()
    sponsor_uid = UID_BASE + 401
    c1_uid = UID_BASE + 402  # Анна, STAR_2, points=100, nso=500, balance=30
    c2_uid = UID_BASE + 403  # Борис, DIRECTOR, points=40, nso=3200, balance=200
    c3_uid = UID_BASE + 404  # Виктор, STAR_1, points=0, nso=1500, balance=80
    c4_uid = UID_BASE + 405  # Галина, ASSISTANT, points=0, nso=100, balance=10

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        _restore_coral_rank_config(conn)
        _cleanup_range(conn, sponsor_uid, c4_uid)
        _seed_db_user(conn, sponsor_uid, name="Спонсор 034", referrer_id=sponsor_uid, status="DIRECTOR")
        _seed_db_user(conn, c1_uid, name="Анна Альфа", referrer_id=sponsor_uid, points=100, nso=500, status="STAR_2")
        _seed_db_user(conn, c2_uid, name="Борис Бета", referrer_id=sponsor_uid, points=40, nso=3200, status="DIRECTOR")
        _seed_db_user(conn, c3_uid, name="Виктор Гамма", referrer_id=sponsor_uid, points=0, nso=1500, status="STAR_1")
        _seed_db_user(conn, c4_uid, name="Галина Дельта", referrer_id=sponsor_uid, points=0, nso=100, status="ASSISTANT")
        conn.execute("UPDATE referral SET balance = 30 WHERE user_id = %s", (c1_uid,))
        conn.execute("UPDATE referral SET balance = 200 WHERE user_id = %s", (c2_uid,))
        conn.execute("UPDATE referral SET balance = 80 WHERE user_id = %s", (c3_uid,))
        conn.execute("UPDATE referral SET balance = 10 WHERE user_id = %s", (c4_uid,))
        conn.commit()

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, sponsor_uid)

        # POS: default points_desc sort
        resp_default = client.get("/api/v1/referral/me")
        assert resp_default.status_code == 200, resp_default.text
        data_default = resp_default.json()
        assert data_default["total_direct"] == 4
        assert [item["user_id"] for item in data_default["direct_referrals"]] == [
            c1_uid, c2_uid, c3_uid, c4_uid
        ]

        # POS: filter by q (name partial + user_id substring)
        resp_q_name = client.get("/api/v1/referral/me", params={"q": "борис"})
        assert resp_q_name.status_code == 200
        assert resp_q_name.json()["total_direct"] == 1
        assert [i["user_id"] for i in resp_q_name.json()["direct_referrals"]] == [c2_uid]

        resp_q_id = client.get("/api/v1/referral/me", params={"q": str(c3_uid)[-4:]})
        assert resp_q_id.status_code == 200
        assert [i["user_id"] for i in resp_q_id.json()["direct_referrals"]] == [c3_uid]

        # POS: filter by status
        resp_status = client.get("/api/v1/referral/me", params={"status": "DIRECTOR"})
        assert resp_status.status_code == 200
        assert resp_status.json()["total_direct"] == 1
        assert [i["user_id"] for i in resp_status.json()["direct_referrals"]] == [c2_uid]

        # POS: filter by active=active and active=inactive
        resp_active = client.get("/api/v1/referral/me", params={"active": "active"})
        assert resp_active.status_code == 200
        assert resp_active.json()["total_direct"] == 2
        assert [i["user_id"] for i in resp_active.json()["direct_referrals"]] == [c1_uid, c2_uid]

        resp_inactive = client.get("/api/v1/referral/me", params={"active": "inactive"})
        assert resp_inactive.status_code == 200
        assert resp_inactive.json()["total_direct"] == 2
        assert [i["user_id"] for i in resp_inactive.json()["direct_referrals"]] == [c3_uid, c4_uid]

        # POS: all sort modes
        assert [
            i["user_id"]
            for i in client.get("/api/v1/referral/me", params={"sort": "nso_desc"}).json()["direct_referrals"]
        ] == [c2_uid, c3_uid, c1_uid, c4_uid]

        assert [
            i["user_id"]
            for i in client.get("/api/v1/referral/me", params={"sort": "balance_desc"}).json()["direct_referrals"]
        ] == [c2_uid, c3_uid, c1_uid, c4_uid]

        assert [
            i["user_id"]
            for i in client.get("/api/v1/referral/me", params={"sort": "status_desc"}).json()["direct_referrals"]
        ] == [c2_uid, c1_uid, c3_uid, c4_uid]

        assert [
            i["user_id"]
            for i in client.get("/api/v1/referral/me", params={"sort": "name_asc"}).json()["direct_referrals"]
        ] == [c1_uid, c2_uid, c3_uid, c4_uid]

        # NEU / BND: non-matching q returns empty list, unknown sort falls back to points_desc
        resp_empty = client.get("/api/v1/referral/me", params={"q": "NoSuchUser999"})
        assert resp_empty.status_code == 200
        assert resp_empty.json()["total_direct"] == 0
        assert resp_empty.json()["direct_referrals"] == []

        resp_bad_sort = client.get(
            "/api/v1/referral/me",
            params={"sort": "unknown_column; DROP TABLE referral;--"},
        )
        assert resp_bad_sort.status_code == 200
        assert [i["user_id"] for i in resp_bad_sort.json()["direct_referrals"]] == [
            c1_uid, c2_uid, c3_uid, c4_uid
        ]


def test_tov034_lazy_tree_pagination_and_security() -> None:
    dsn = _test_dsn()
    root_uid = UID_BASE + 410
    d1_uid = UID_BASE + 411  # points=90, has 2 grandchildren
    d2_uid = UID_BASE + 412  # points=70, has 0 grandchildren
    d3_uid = UID_BASE + 413  # points=50, has 1 grandchild
    d4_uid = UID_BASE + 414  # points=30, has 0 grandchildren
    d5_uid = UID_BASE + 415  # points=10, has 0 grandchildren
    gc1_uid = UID_BASE + 416
    gc2_uid = UID_BASE + 417
    gc3_uid = UID_BASE + 418
    stranger_uid = UID_BASE + 419
    admin_uid = UID_BASE + 420

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        _restore_coral_rank_config(conn)
        _cleanup_range(conn, root_uid, admin_uid)
        _seed_db_user(conn, root_uid, name="Корень 034", referrer_id=root_uid, points=100, status="DIRECTOR")
        _seed_db_user(conn, d1_uid, name="Дитя 1", referrer_id=root_uid, points=90, status="STAR_2")
        _seed_db_user(conn, d2_uid, name="Дитя 2", referrer_id=root_uid, points=70, status="STAR_1")
        _seed_db_user(conn, d3_uid, name="Дитя 3", referrer_id=root_uid, points=50, status="STAR_1")
        _seed_db_user(conn, d4_uid, name="Дитя 4", referrer_id=root_uid, points=30, status="ASSISTANT")
        _seed_db_user(conn, d5_uid, name="Дитя 5", referrer_id=root_uid, points=10, status="ASSISTANT")
        _seed_db_user(conn, gc1_uid, name="Внук 1", referrer_id=d1_uid, points=20, status="STAR_1")
        _seed_db_user(conn, gc2_uid, name="Внук 2", referrer_id=d1_uid, points=10, status="ASSISTANT")
        _seed_db_user(conn, gc3_uid, name="Внук 3", referrer_id=d3_uid, points=15, status="ASSISTANT")
        _seed_db_user(conn, stranger_uid, name="Чужой 034", referrer_id=stranger_uid, points=0)
        _seed_db_user(conn, admin_uid, name="Админ 034", referrer_id=admin_uid, points=0)
        conn.execute("UPDATE users SET rights = 'admin' WHERE user_id = %s", (admin_uid,))
        conn.commit()

    app = create_app(DatabasePool(dsn))
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, root_uid)

        # POS: lazy loading /api/v1/referral/tree?children_limit=2
        lazy_resp = client.get("/api/v1/referral/tree", params={"children_limit": 2})
        assert lazy_resp.status_code == 200, lazy_resp.text
        lazy = lazy_resp.json()
        assert lazy["root_user_id"] == root_uid
        assert lazy["total_nodes"] == 3
        assert lazy["max_depth"] == 1
        root_node = lazy["tree"][0]
        assert root_node["children_count"] == 5
        assert root_node["has_more_children"] is True
        assert [c["user_id"] for c in root_node["children"]] == [d1_uid, d2_uid]
        assert root_node["children"][0]["children"] == []
        assert root_node["children"][0]["children_count"] == 2
        assert root_node["children"][0]["has_more_children"] is True
        assert root_node["children"][1]["children_count"] == 0
        assert root_node["children"][1]["has_more_children"] is False

        # POS: pagination via /api/v1/referral/tree/children
        p0 = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": root_uid, "limit": 2, "offset": 0},
        )
        assert p0.status_code == 200, p0.text
        b0 = p0.json()
        assert b0["parent_id"] == root_uid
        assert b0["total"] == 5
        assert b0["offset"] == 0
        assert b0["limit"] == 2
        assert b0["has_more"] is True
        assert [i["user_id"] for i in b0["items"]] == [d1_uid, d2_uid]

        p2 = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": root_uid, "limit": 2, "offset": 2},
        )
        assert p2.status_code == 200, p2.text
        b2 = p2.json()
        assert b2["has_more"] is True
        assert [i["user_id"] for i in b2["items"]] == [d3_uid, d4_uid]
        assert b2["items"][0]["children_count"] == 1
        assert b2["items"][0]["has_more_children"] is True

        p4 = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": root_uid, "limit": 2, "offset": 4},
        )
        assert p4.status_code == 200, p4.text
        b4 = p4.json()
        assert b4["has_more"] is False
        assert [i["user_id"] for i in b4["items"]] == [d5_uid]

        # POS (SEC subtree owner): root_uid can expand d1_uid's children
        sub_resp = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": d1_uid, "limit": 10, "offset": 0},
        )
        assert sub_resp.status_code == 200, sub_resp.text
        assert [i["user_id"] for i in sub_resp.json()["items"]] == [gc1_uid, gc2_uid]

        # NEU / BND: non-matching filter & unknown sort on /tree/children
        empty_children = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": root_uid, "q": "NoMatch999"},
        )
        assert empty_children.status_code == 200
        assert empty_children.json()["total"] == 0
        assert empty_children.json()["has_more"] is False
        assert empty_children.json()["items"] == []

        bad_sort_children = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": root_uid, "sort": "invalid_sort_key", "limit": 2},
        )
        assert bad_sort_children.status_code == 200
        assert [i["user_id"] for i in bad_sort_children.json()["items"]] == [d1_uid, d2_uid]

        # SEC: stranger cannot access root_uid or d1_uid children (403)
        _login(client, stranger_uid)
        forbid_root = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": root_uid},
        )
        assert forbid_root.status_code == 403, forbid_root.text

        forbid_d1 = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": d1_uid},
        )
        assert forbid_d1.status_code == 403, forbid_d1.text

        # SEC: downline user (gc1_uid) cannot access upline (root_uid) children (403)
        _login(client, gc1_uid)
        forbid_up = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": root_uid},
        )
        assert forbid_up.status_code == 403, forbid_up.text

        # SEC: admin can access any parent_id (200)
        _login(client, admin_uid)
        admin_resp = client.get(
            "/api/v1/referral/tree/children",
            params={"parent_id": d1_uid, "limit": 10, "offset": 0},
        )
        assert admin_resp.status_code == 200, admin_resp.text
        assert [i["user_id"] for i in admin_resp.json()["items"]] == [gc1_uid, gc2_uid]
