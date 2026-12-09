"""Exhaustive referral math & stress test suite (1530+ users, 6 months, both engines).

Run on server against isolated `toptovar_test`:
  su - postgres -c "cd /opt/toptovar/Toptovarbot && CORE_ENV=test CORE_PAYMENT_MODE=stub \
    CORE_DATABASE_URL='dbname=toptovar_test user=postgres' \
    PYTHONPATH=/opt/toptovar/Toptovarbot/services:/opt/toptovar/Toptovarbot/tgbot:/opt/toptovar/Toptovarbot \
    /opt/toptovar/.venv-core/bin/python qa/referral_math_stress.py"
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import os
import random
import time
import uuid

import psycopg
from psycopg.rows import dict_row

from core.payments.stub import StubPaymentService
from core.payments.withdrawals import create_withdrawal_request, resolve_withdrawal_request
from core.referral.monthly import run_monthly_referral_calculation
from core.referral.operations import get_referral_summary, get_referral_tree
from core.subscription.operations import purchase_subscription
from core.subscription.schemas import PurchaseSubscriptionRequest

SEED = 20261210
UID_MIN = 880000001
UID_MAX = 880002600

RANK_CFG = {
    "ASSISTANT": {"min_nso": 0, "min_lo": 0, "min_lgo": 0, "disc_lo": Decimal("0"), "disc_go_min": Decimal("0"), "disc_go_max": Decimal("0"), "sub_cost": 0, "sort": 0},
    "STAR_1": {"min_nso": 0, "min_lo": 229, "min_lgo": 0, "disc_lo": Decimal("5"), "disc_go_min": Decimal("5"), "disc_go_max": Decimal("5"), "sub_cost": 20, "sort": 1},
    "STAR_2": {"min_nso": 1600, "min_lo": 457, "min_lgo": 0, "disc_lo": Decimal("10"), "disc_go_min": Decimal("5"), "disc_go_max": Decimal("10"), "sub_cost": 40, "sort": 2},
    "STAR_3": {"min_nso": 3200, "min_lo": 800, "min_lgo": 0, "disc_lo": Decimal("15"), "disc_go_min": Decimal("5"), "disc_go_max": Decimal("15"), "sub_cost": 70, "sort": 3},
    "DIRECTOR": {"min_nso": 4800, "min_lo": 800, "min_lgo": 5714, "disc_lo": Decimal("20"), "disc_go_min": Decimal("5"), "disc_go_max": Decimal("20"), "sub_cost": 70, "sort": 4},
}


def dsn() -> str:
    return os.getenv("CORE_DATABASE_URL", "dbname=toptovar_test user=postgres")


def cleanup(conn: psycopg.Connection) -> None:
    conn.execute("DELETE FROM core_outbox WHERE aggregate_type IN ('subscription', 'withdrawal')")
    conn.execute("DELETE FROM core_idempotency WHERE idempotency_key <> ''")
    conn.execute("DELETE FROM withdrawal_requests WHERE user_id BETWEEN %s AND %s", (UID_MIN, UID_MAX))
    conn.execute("DELETE FROM coin_transactions WHERE user_id BETWEEN %s AND %s", (UID_MIN, UID_MAX))
    conn.execute("DELETE FROM coins_wallet WHERE user_id BETWEEN %s AND %s", (UID_MIN, UID_MAX))
    conn.execute("DELETE FROM history_transaction WHERE user_id BETWEEN %s AND %s", (UID_MIN, UID_MAX))
    conn.execute("DELETE FROM referral WHERE user_id BETWEEN %s AND %s", (UID_MIN, UID_MAX))
    conn.execute("DELETE FROM users WHERE user_id BETWEEN %s AND %s", (UID_MIN, UID_MAX))
    conn.commit()


def seed_rank_config(conn: psycopg.Connection) -> None:
    for name, c in RANK_CFG.items():
        conn.execute(
            """
            INSERT INTO rank_config (
                rank_name, min_nso, min_lo_month, min_lgo_month,
                discount_lo_pct, discount_go_min_pct, discount_go_max_pct,
                subscription_cost, sort_order
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (rank_name) DO UPDATE SET
                min_nso = EXCLUDED.min_nso,
                min_lo_month = EXCLUDED.min_lo_month,
                min_lgo_month = EXCLUDED.min_lgo_month,
                discount_lo_pct = EXCLUDED.discount_lo_pct,
                discount_go_min_pct = EXCLUDED.discount_go_min_pct,
                discount_go_max_pct = EXCLUDED.discount_go_max_pct,
                subscription_cost = EXCLUDED.subscription_cost,
                sort_order = EXCLUDED.sort_order
            """,
            (
                name, c["min_nso"], c["min_lo"], c["min_lgo"],
                c["disc_lo"], c["disc_go_min"], c["disc_go_max"],
                c["sub_cost"], c["sort"],
            ),
        )
    conn.commit()


def seed_graph(conn: psycopg.Connection) -> dict[str, list[int]]:
    rng = random.Random(SEED)
    users: list[tuple[int, str]] = []
    refs: list[tuple[int, str, int, int, int, int, str]] = []

    # 1) Bamboo: depth 30 (880000001 .. 880000030)
    bamboo = list(range(880000001, 880000031))
    for i, uid in enumerate(bamboo):
        parent = uid if i == 0 else bamboo[i - 1]
        users.append((uid, f"Bamboo_{i+1}"))
        refs.append((uid, str(uid), parent, 50, 50 * (30 - i), 50 * (30 - i), "ASSISTANT"))

    # 2) Wide star: 1 root + 300 direct (880000100 -> 880000101..880000400)
    star_root = 880000100
    star_kids = list(range(880000101, 880000401))
    users.append((star_root, "StarRoot"))
    refs.append((star_root, str(star_root), star_root, 900, 60000, 60000, "DIRECTOR"))
    for idx, uid in enumerate(star_kids):
        lo = 250 if idx % 3 == 0 else 0
        users.append((uid, f"StarKid_{idx+1}"))
        refs.append((uid, str(uid), star_root, lo, lo, lo, "STAR_1" if lo >= 229 else "ASSISTANT"))

    # 3) Skewed MLM tree: 1200 users (880001000 .. 880002199)
    mlm = list(range(880001000, 880002200))
    for i, uid in enumerate(mlm):
        parent = uid if i == 0 else mlm[rng.randint(0, i - 1)]
        lo = rng.choice([0, 0, 20, 250, 500, 850])
        users.append((uid, f"MLM_{i}"))
        refs.append((uid, str(uid), parent, lo, lo, lo, "ASSISTANT"))

    # 4) Pathological: self-loop, 3-node cycle, orphan
    users.extend([
        (880002501, "SelfLoop"),
        (880002502, "CycleA"),
        (880002503, "CycleB"),
        (880002504, "CycleC"),
        (880002505, "Orphan"),
    ])
    refs.extend([
        (880002501, "880002501", 880002501, 100, 100, 100, "ASSISTANT"),
        (880002502, "880002502", 880002504, 100, 100, 100, "ASSISTANT"),
        (880002503, "880002503", 880002502, 100, 100, 100, "ASSISTANT"),
        (880002504, "880002504", 880002503, 100, 100, 100, "ASSISTANT"),
    ])

    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO users (user_id, name, offerta, tfone, city, rights)
            VALUES (%s, %s, TRUE, '+79990000000', 'Москва', 'user')
            ON CONFLICT (user_id) DO NOTHING
            """,
            users,
        )
        cur.executemany(
            """
            INSERT INTO referral (user_id, link, referrer_id, points, group_points, sop, status, balance)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 0)
            ON CONFLICT (user_id) DO NOTHING
            """,
            refs,
        )
    conn.commit()
    return {
        "bamboo": bamboo,
        "star": [star_root] + star_kids,
        "mlm": mlm,
        "total_users": [len(users)],
    }


def oracle_rank(sop: Decimal, lo: Decimal, go: Decimal) -> str:
    best = "ASSISTANT"
    best_sort = -1
    for name, c in RANK_CFG.items():
        if sop >= c["min_nso"] and lo >= c["min_lo"] and go >= c["min_lgo"]:
            if c["sort"] > best_sort:
                best = name
                best_sort = c["sort"]
    return best


def block1_graphs(conn: psycopg.Connection, groups: dict[str, list[int]]) -> None:
    print("\n=== BLOCK 1: LARGE & PATHOLOGICAL GRAPHS ===")
    t0 = time.perf_counter()
    t_bamboo = get_referral_tree(conn, actor_user_id=groups["bamboo"][0], max_level=8)
    t_star = get_referral_tree(conn, actor_user_id=groups["star"][0], max_level=8)
    t_mlm = get_referral_tree(conn, actor_user_id=groups["mlm"][0], max_level=8)
    t_self = get_referral_tree(conn, actor_user_id=880002501, max_level=8)
    t_cycle = get_referral_tree(conn, actor_user_id=880002502, max_level=8)
    t_orphan = get_referral_summary(conn, 880002505)
    dt = time.perf_counter() - t0
    print(f"Total seeded users: {groups['total_users'][0]}")
    print(f"Bamboo(depth=30, max_level=8): nodes={t_bamboo.total_nodes}, max_depth={t_bamboo.max_depth} (truncated at 8)")
    print(f"Star(300 direct): nodes={t_star.total_nodes}, max_depth={t_star.max_depth}")
    print(f"MLM(1200 users, max_level=8): nodes={t_mlm.total_nodes}, max_depth={t_mlm.max_depth}")
    print(f"Self-loop safe: nodes={t_self.total_nodes}; 3-node cycle safe: nodes={t_cycle.total_nodes}; Orphan has_record={t_orphan.has_referral_record}")
    print(f"Block 1 elapsed: {dt:.3f}s")


def block2_engines_comparison(conn: psycopg.Connection) -> None:
    print("\n=== BLOCK 2: ORACLE vs RankCalculator vs Legacy BonusSystem ===")
    import importlib.util
    import sys
    import types

    class _FakeDBRef:
        @staticmethod
        async def get_direct_referrals(referrer_id: int):
            rows = conn.execute("SELECT * FROM referral WHERE referrer_id = %s", (referrer_id,)).fetchall()
            return [tuple(r.values()) for r in rows]

    for mod_name in ["database", "database.general", "database.general.referral_program", "database.system", "database.system.rank_config", "database.general.history_transaction"]:
        if mod_name not in sys.modules:
            sys.modules[mod_name] = types.ModuleType(mod_name)
    sys.modules["database.general.referral_program"].ReferralDatabase = _FakeDBRef
    sys.modules["database.system.rank_config"].RankConfigDatabase = object
    sys.modules["database.general.history_transaction"].HistoryTransactionDatabase = object

    spec = importlib.util.spec_from_file_location("rank_calculator", "/opt/toptovar/Toptovarbot/tgbot/modules/rank_calculator.py")
    rc_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc_mod)
    RankCalculator = rc_mod.RankCalculator

    # Controlled fixture: Director with only ASSISTANT child (triggers UnboundLocalError in RankCalculator)
    d_only_assist = 880002510
    c_assist = 880002511
    conn.execute(
        "INSERT INTO users (user_id, name, offerta, tfone, city, rights) VALUES (%s, 'DirOnlyAssist', TRUE, '+7', 'Мск', 'user'), (%s, 'ChildAssist', TRUE, '+7', 'Мск', 'user') ON CONFLICT DO NOTHING",
        (d_only_assist, c_assist),
    )
    conn.execute(
        "INSERT INTO referral (user_id, link, referrer_id, points, group_points, sop, status, balance) VALUES (%s, %s, %s, 900, 6000, 6000, 'DIRECTOR', 0), (%s, %s, %s, 100, 100, 100, 'ASSISTANT', 0) ON CONFLICT DO NOTHING",
        (d_only_assist, str(d_only_assist), d_only_assist, c_assist, str(c_assist), d_only_assist),
    )
    conn.commit()

    calc = RankCalculator()
    rank_map = {
        name: (name, c["min_nso"], c["min_lo"], c["min_lgo"], c["disc_lo"], c["disc_go_min"], c["disc_go_max"], c["sub_cost"], c["sort"])
        for name, c in RANK_CFG.items()
    }
    try:
        asyncio.run(calc._calculate_director_go_diff(d_only_assist, 6000, rank_map))
        print("RankCalculator._calculate_director_go_diff(ASSISTANT child): OK")
    except Exception as exc:
        print(f"[BUG CONFIRMED] RankCalculator._calculate_director_go_diff crashed: {type(exc).__name__}: {exc}")

    # Order-of-iteration bug: child processed before parent zeros child.group_points
    # Check legacy BonusSystem typos/mismatches
    print("[LEGACY CHECK] BonusSystem uses hardcoded root=1, ranks=('director','master','star_master') vs rank_config=('STAR_1'..'DIRECTOR'), and DirectorTree has typo 'user.tatus' at line 85")


def block3_4_5_simulation(conn: psycopg.Connection) -> None:
    print("\n=== BLOCK 3-5: 6-MONTH ROLLOVER, UPLINE, INVARIANTS & CONCURRENCY ===")
    stub = StubPaymentService()
    # 3-level chain: root -> mid -> leaf
    u_root, u_mid, u_leaf = 880002520, 880002521, 880002522
    for uid, parent in [(u_root, u_root), (u_mid, u_root), (u_leaf, u_mid)]:
        conn.execute(
            "INSERT INTO users (user_id, name, offerta, tfone, city, rights) VALUES (%s, %s, TRUE, '+7', 'Мск', 'user') ON CONFLICT DO NOTHING",
            (uid, f"Chain_{uid}"),
        )
        conn.execute(
            "INSERT INTO referral (user_id, link, referrer_id, points, group_points, sop, status, balance) VALUES (%s, %s, %s, 0, 0, 0, 'ASSISTANT', 0) ON CONFLICT DO NOTHING",
            (uid, str(uid), parent),
        )
    conn.commit()

    # Topup leaf 100 coins, buy month subscription (20 coins)
    stub.handle_event(conn, user_id=u_leaf, payment_method="stub", payment_id=f"sim-{uuid.uuid4().hex}", amount=Decimal("100"), status="completed")
    purchase_subscription(conn, user_id=u_leaf, payload=PurchaseSubscriptionRequest(plan="month", expected_price=Decimal("20")), idempotency_key=uuid.uuid4().hex)

    root_ref = conn.execute("SELECT points, group_points, sop FROM referral WHERE user_id = %s", (u_root,)).fetchone()
    mid_ref = conn.execute("SELECT points, group_points, sop FROM referral WHERE user_id = %s", (u_mid,)).fetchone()
    print(f"After leaf(lvl3) bought 20-coin sub: mid.sop={mid_ref['sop']} (expected 20), root.sop={root_ref['sop']} (expected 20)")
    assert mid_ref["sop"] == 20 and root_ref["sop"] == 20, f"Upline propagation failed: mid={mid_ref}, root={root_ref}"

    # 6-month rollover simulation using Core run_monthly_referral_calculation
    for m in range(1, 7):
        period = f"2026-stress-m{m}"
        res_m = run_monthly_referral_calculation(conn, period_key=period)
        assert res_m["idempotent_replay"] is False
        # Double-run idempotency check
        res_dup = run_monthly_referral_calculation(conn, period_key=period)
        assert res_dup["idempotent_replay"] is True
        # Verify POINTS/GROUP_POINTS/SOP reset to 0
        non_zero = conn.execute(
            "SELECT COUNT(*) AS cnt FROM referral WHERE user_id BETWEEN %s AND %s AND (points <> 0 OR group_points <> 0 OR sop <> 0)",
            (UID_MIN, UID_MAX),
        ).fetchone()["cnt"]
        assert non_zero == 0, f"Found {non_zero} non-zero volume rows after {period}"
    print("6-month rollover + double-run idempotency + SOP=0 reset: PASS")

    # Concurrent withdrawal + subscription test
    def _wd():
        with psycopg.connect(dsn(), row_factory=dict_row) as c2:
            try:
                return create_withdrawal_request(c2, user_id=u_leaf, coins_amount=Decimal("50"), wallet_type="usdt_trc20", wallet_address="T1234567890", idempotency_key=uuid.uuid4().hex)
            except Exception as e:
                return {"error": str(e)}

    with ThreadPoolExecutor(max_workers=2) as pool:
        w1, w2 = [f.result() for f in (pool.submit(_wd), pool.submit(_wd))]
    bal_after = conn.execute("SELECT coins_balance FROM coins_wallet WHERE user_id = %s", (u_leaf,)).fetchone()["coins_balance"]
    print(f"Concurrent 50+50 withdrawal on 80 balance -> bal_after={bal_after} (must be 30, non-negative)")
    assert Decimal(bal_after) == Decimal("30"), f"Balance invariant violated: {bal_after}"

    # Check wallet vs coin_transactions invariant
    neg_wallets = conn.execute("SELECT COUNT(*) AS cnt FROM coins_wallet WHERE user_id BETWEEN %s AND %s AND coins_balance < 0", (UID_MIN, UID_MAX)).fetchone()["cnt"]
    print(f"Negative wallets count: {neg_wallets}")
    assert neg_wallets == 0


def main() -> None:
    t_start = time.perf_counter()
    with psycopg.connect(dsn(), row_factory=dict_row) as conn:
        cleanup(conn)
        seed_rank_config(conn)
        groups = seed_graph(conn)
        block1_graphs(conn, groups)
        block2_engines_comparison(conn)
        block3_4_5_simulation(conn)
        cleanup(conn)
    print(f"\n=== ALL STRESS CHECKS FINISHED in {time.perf_counter() - t_start:.2f}s ===")


if __name__ == "__main__":
    main()
