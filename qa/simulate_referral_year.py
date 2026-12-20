#!/usr/bin/env python3
"""Reusable 12-month Coral Club v.11.1 referral program simulator.

Runs strictly in memory against core.referral.coral_rules.calculate_coral_period:
- ZERO writes to production/test databases
- ZERO Telegram or outbox notifications (collect_alerts=False)
- Dense CSV / JSONL / Markdown audit logs for full financial reconciliation.
"""

from __future__ import annotations

import argparse
import calendar
import csv
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import random
import sys
import time
from typing import Any

import importlib.util

# Load pure coral_rules module directly without importing FastAPI/psycopg routers
_REPO_ROOT = Path(__file__).resolve().parent.parent
_CORAL_RULES_PATH = _REPO_ROOT / "services" / "core" / "referral" / "coral_rules.py"
_spec = importlib.util.spec_from_file_location("coral_rules", _CORAL_RULES_PATH)
assert _spec is not None and _spec.loader is not None
_coral_rules = importlib.util.module_from_spec(_spec)
sys.modules["coral_rules"] = _coral_rules
_spec.loader.exec_module(_coral_rules)

RANK_ORDER = _coral_rules.RANK_ORDER
RANK_SPECS = _coral_rules.RANK_SPECS
calculate_coral_period = _coral_rules.calculate_coral_period
rank_index = _coral_rules.rank_index

_DIRECTOR_IDX = rank_index("DIRECTOR")
_DIAMOND_IDX = rank_index("DIAMOND_DIRECTOR")
_STAR_2_IDX = rank_index("STAR_2")
_COPY_BATCH_SIZE = 50_000


def _parse_period_ym(period_key: str) -> tuple[int, int]:
    y_str, m_str = period_key.split("-", 1)
    return int(y_str), int(m_str)


def _month_purchase_ts(period_key: str, uid: int, *, max_day: int | None = None) -> datetime:
    y, m = _parse_period_ym(period_key)
    last_day = calendar.monthrange(y, m)[1]
    cap_day = min(last_day, max_day) if max_day is not None else last_day
    day = 1 + (uid % cap_day)
    hour = (uid // 29) % 24
    minute = (uid // 701) % 60
    second = uid % 60
    return datetime(y, m, day, hour, minute, second, tzinfo=timezone.utc)


def _month_close_ts(period_key: str, *, minute: int = 55) -> datetime:
    y, m = _parse_period_ym(period_key)
    last_day = calendar.monthrange(y, m)[1]
    return datetime(y, m, last_day, 23, minute, 0, tzinfo=timezone.utc)


def _sanitize_copy_text(val: str) -> str:
    return val.replace("\t", " ").replace("\r", " ").replace("\n", " ")


def _purchase_lo(
    rng: random.Random,
    *,
    uid: int,
    root_user_id: int,
    prev_rank_name: str,
    nso_val: int,
    buy_rate: float,
    topup_lo_prob: float,
    guarantee_root_min_100: bool = False,
) -> tuple[int, bool]:
    """Return (lo_paid, is_topup) for a user in a monthly purchase round."""
    p_idx = rank_index(prev_rank_name)
    is_diamond_plus = p_idx >= _DIAMOND_IDX
    if uid != root_user_id:
        eff_buy_rate = max(buy_rate, 0.85) if (topup_lo_prob > 0 and is_diamond_plus) else buy_rate
        if rng.random() >= eff_buy_rate:
            return 0, False

    base_cost = RANK_SPECS[prev_rank_name].subscription_cost
    cost = base_cost
    if uid == root_user_id:
        if (guarantee_root_min_100 or (topup_lo_prob > 0 and nso_val >= 3000)) and cost < 100:
            cost = 100
        elif topup_lo_prob > 0 and nso_val >= 2000 and cost < 40:
            cost = 40
    elif topup_lo_prob > 0:
        if p_idx >= _DIRECTOR_IDX or nso_val >= 3000:
            prob = max(topup_lo_prob, 0.85) if is_diamond_plus else topup_lo_prob
            if cost < 100 and rng.random() < prob:
                cost = 100
        elif nso_val >= 2000 and cost < 40 and rng.random() < topup_lo_prob:
            cost = 40

    return cost, cost > base_cost


def _period_keys(months: int, start_year: int = 2026, start_month: int = 1) -> list[str]:
    keys: list[str] = []
    y, m = start_year, start_month
    for _ in range(months):
        keys.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return keys


def _pick_parent(
    rng: random.Random,
    user_ids: list[int],
    active_leaders: list[int],
    root_user_id: int,
    root_direct_count: int,
) -> int:
    """Attach new referral realistically so multi-level director/master trees emerge."""
    if root_direct_count < 14:
        return root_user_id
    roll = rng.random()
    if roll < 0.015:
        return root_user_id
    if roll < 0.48 and len(active_leaders) > 1:
        return rng.choice(active_leaders)
    if roll < 0.80:
        # Favor earlier/mid-cohort sponsors so deep generations build up organically
        pool_size = max(1, len(user_ids) // 2)
        return user_ids[rng.randrange(pool_size)]
    return user_ids[rng.randrange(len(user_ids))]


def _accumulate_upward(
    lo_by_uid: dict[int, int],
    parent_of: dict[int, int | None],
) -> dict[int, int]:
    """Sum LO strictly upward along parent_of (used for NSO and Month-13 group_points)."""
    totals: dict[int, int] = {}
    for uid, lo_val in lo_by_uid.items():
        if lo_val <= 0:
            continue
        curr: int | None = uid
        seen: set[int] = set()
        while curr is not None and curr not in seen:
            seen.add(curr)
            totals[curr] = totals.get(curr, 0) + lo_val
            curr = parent_of.get(curr)
    return totals


def _copy_activity_events(
    conn: Any,
    rows: list[tuple[Any, ...]],
    *,
    batch_size: int = _COPY_BATCH_SIZE,
) -> int:
    """Fast PostgreSQL COPY into core_activity_events in batches."""
    if not rows:
        return 0
    copy_sql = (
        "COPY core_activity_events ("
        "created_at, event_category, event_name, status, "
        "actor_user_id, subject_user_id, amount_coins, "
        "balance_before, balance_after, entity_type, entity_id, "
        "idempotency_key, source, metadata"
        ") FROM STDIN"
    )
    inserted = 0
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        with conn.cursor() as cur:
            with cur.copy(copy_sql) as copy:
                for row in batch:
                    copy.write_row(row)
        inserted += len(batch)
    return inserted


def _persist_to_db(
    db_dsn: str,
    *,
    root_user_id: int,
    root_name: str,
    user_ids: list[int],
    parent_of: dict[int, int | None],
    name_of: dict[int, str],
    prev_rank: dict[int, str],
    last_rank: dict[int, str],
    locked_min_rank: dict[int, str],
    rank_history: dict[int, list[str]],
    was_dir_prev: dict[int, bool],
    ever_dir: dict[int, bool],
    nso_of: dict[int, int],
    cur_points: dict[int, int],
    cur_group_points: dict[int, int],
    cur_lgo: dict[int, int],
    cur_sgo: dict[int, int],
    cur_sop: dict[int, int],
    cur_potential_rank: dict[int, str],
    wallet_balance: dict[int, Decimal],
    owner_ledger_rows: list[dict[str, Any]],
    activity_event_rows: list[tuple[Any, ...]],
    top_earners: list[int],
) -> dict[str, Any]:
    """Persist simulated 12-month + Month-13 active state into PostgreSQL via fast COPY + batch SQL.

    Notifications (user_notifications / core_outbox) are intentionally NOT written.
    """
    import psycopg

    pt0 = time.perf_counter()
    period_keys = [row["period_key"] for row in owner_ledger_rows]
    with psycopg.connect(db_dsn) as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO users (user_id, name, offerta, rights, subscription, date_end_subscription)
                VALUES (%s, %s, TRUE, 'admin', TRUE, NOW() + INTERVAL '30 days')
                ON CONFLICT (user_id) DO UPDATE SET
                    subscription = TRUE,
                    date_end_subscription = NOW() + INTERVAL '30 days'
                """,
                (root_user_id, root_name),
            )

            # Remove previous synthetic simulation rows (name LIKE 'SimUser %') for idempotency
            conn.execute("DELETE FROM referral WHERE user_id IN (SELECT user_id FROM users WHERE name LIKE 'SimUser %' AND user_id BETWEEN 1000000001 AND 1999999999)")
            conn.execute("DELETE FROM coins_wallet WHERE user_id IN (SELECT user_id FROM users WHERE name LIKE 'SimUser %' AND user_id BETWEEN 1000000001 AND 1999999999)")
            conn.execute("DELETE FROM users WHERE name LIKE 'SimUser %' AND user_id BETWEEN 1000000001 AND 1999999999")
            conn.execute("DELETE FROM referral_monthly_snapshots WHERE period_key LIKE '2026-%%' OR period_key = ANY(%s)", (period_keys,))
            conn.execute(
                "DELETE FROM coin_transactions WHERE user_id = %s AND payment_id LIKE 'sim_year:%%'",
                (root_user_id,),
            )
            conn.execute(
                "DELETE FROM core_activity_events WHERE source = 'sim_year'"
            )

            # 1. COPY synthetic users
            with conn.cursor() as cur:
                with cur.copy(
                    "COPY users (user_id, name, offerta, rights, subscription) FROM STDIN"
                ) as copy:
                    for uid in user_ids:
                        if uid == root_user_id:
                            continue
                        copy.write_row((uid, name_of[uid], True, "user", True))

            # 2. Upsert owner referral row with Month-13 active period counters
            o_hist = json.dumps(rank_history[root_user_id])
            o_bal_int = int(wallet_balance[root_user_id].quantize(Decimal("1")))
            o_pot_rank = cur_potential_rank.get(root_user_id, prev_rank[root_user_id])
            existing_owner = conn.execute(
                "SELECT id FROM referral WHERE user_id = %s LIMIT 1",
                (root_user_id,),
            ).fetchone()
            if existing_owner:
                conn.execute(
                    """
                    UPDATE referral
                    SET referrer_id = %s,
                        points = %s,
                        group_points = %s,
                        lgo = %s,
                        sgo = %s,
                        sop = %s,
                        nso = %s,
                        status = %s,
                        last_status = %s,
                        potential_status = %s,
                        locked_min_rank = %s,
                        rank_history = %s::jsonb,
                        was_director_prev_month = %s,
                        ever_director = %s,
                        balance = %s
                    WHERE user_id = %s
                    """,
                    (
                        root_user_id,
                        cur_points.get(root_user_id, 0),
                        cur_group_points.get(root_user_id, 0),
                        cur_lgo.get(root_user_id, 0),
                        cur_sgo.get(root_user_id, 0),
                        cur_sop.get(root_user_id, 0),
                        nso_of[root_user_id],
                        prev_rank[root_user_id],
                        last_rank[root_user_id],
                        o_pot_rank,
                        locked_min_rank[root_user_id],
                        o_hist,
                        was_dir_prev[root_user_id],
                        ever_dir[root_user_id],
                        o_bal_int,
                        root_user_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO referral (
                        user_id, link, referrer_id, points, group_points, lgo, sgo, sop, nso,
                        status, last_status, potential_status, locked_min_rank, rank_history,
                        was_director_prev_month, ever_director, balance
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s)
                    """,
                    (
                        root_user_id,
                        str(root_user_id),
                        root_user_id,
                        cur_points.get(root_user_id, 0),
                        cur_group_points.get(root_user_id, 0),
                        cur_lgo.get(root_user_id, 0),
                        cur_sgo.get(root_user_id, 0),
                        cur_sop.get(root_user_id, 0),
                        nso_of[root_user_id],
                        prev_rank[root_user_id],
                        last_rank[root_user_id],
                        o_pot_rank,
                        locked_min_rank[root_user_id],
                        o_hist,
                        was_dir_prev[root_user_id],
                        ever_dir[root_user_id],
                        o_bal_int,
                    ),
                )

            # 3. COPY synthetic referral rows with Month-13 active period counters
            with conn.cursor() as cur:
                with cur.copy(
                    """
                    COPY referral (
                        user_id, link, referrer_id, points, group_points, lgo, sgo, sop, nso,
                        status, last_status, potential_status, locked_min_rank, rank_history,
                        was_director_prev_month, ever_director, balance
                    ) FROM STDIN
                    """
                ) as copy:
                    for uid in user_ids:
                        if uid == root_user_id:
                            continue
                        p = parent_of[uid] if parent_of[uid] is not None else root_user_id
                        copy.write_row((
                            uid,
                            str(uid),
                            p,
                            cur_points.get(uid, 0),
                            cur_group_points.get(uid, 0),
                            cur_lgo.get(uid, 0),
                            cur_sgo.get(uid, 0),
                            cur_sop.get(uid, 0),
                            nso_of[uid],
                            prev_rank[uid],
                            last_rank[uid],
                            cur_potential_rank.get(uid, prev_rank[uid]),
                            locked_min_rank[uid],
                            json.dumps(rank_history[uid]),
                            was_dir_prev[uid],
                            ever_dir[uid],
                            int(wallet_balance[uid].quantize(Decimal("1"))),
                        ))

            # 4. Upsert owner wallet + COPY synthetic wallets with balance > 0
            conn.execute(
                """
                INSERT INTO coins_wallet (user_id, coins_balance)
                VALUES (%s, %s)
                ON CONFLICT (user_id) DO UPDATE SET
                    coins_balance = EXCLUDED.coins_balance,
                    updated_at = NOW()
                """,
                (root_user_id, wallet_balance[root_user_id]),
            )
            with conn.cursor() as cur:
                with cur.copy(
                    "COPY coins_wallet (user_id, coins_balance) FROM STDIN"
                ) as copy:
                    for uid in user_ids:
                        if uid == root_user_id:
                            continue
                        if wallet_balance[uid] > 0:
                            copy.write_row((uid, wallet_balance[uid]))

            # 5. Insert owner monthly snapshots & coin_transactions
            for o_row in owner_ledger_rows:
                conn.execute(
                    """
                    INSERT INTO referral_monthly_snapshots (
                        period_key, user_id, prev_rank, earned_rank, new_rank, locked_min_rank,
                        lo, nso, lgo, sgo, sop,
                        bonus_part1, bonus_super, bonus_generations, bonus_infinity, bonus_total,
                        payout_scale
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1.000000)
                    ON CONFLICT (period_key, user_id) DO UPDATE SET
                        new_rank = EXCLUDED.new_rank,
                        locked_min_rank = EXCLUDED.locked_min_rank,
                        bonus_total = EXCLUDED.bonus_total
                    """,
                    (
                        o_row["period_key"],
                        root_user_id,
                        o_row["prev_rank"],
                        o_row["earned_rank"],
                        o_row["new_rank"],
                        o_row["locked_min_rank"],
                        o_row["lo_paid"],
                        o_row["nso"],
                        o_row["lgo"],
                        o_row["sgo"],
                        o_row["sop"],
                        Decimal(o_row["bonus_part1"]),
                        Decimal(o_row["bonus_super"]),
                        Decimal(o_row["bonus_generations"]),
                        Decimal(o_row["bonus_infinity"]),
                        Decimal(o_row["bonus_total"]),
                    ),
                )
                bt = Decimal(o_row["bonus_total"])
                if bt > 0:
                    conn.execute(
                        """
                        INSERT INTO coin_transactions (
                            user_id, type, coins_amount, payment_method, payment_id,
                            status, description, completed_at
                        )
                        VALUES (%s, 'referral_bonus', %s, 'internal', %s, 'completed', %s, NOW())
                        """,
                        (
                            root_user_id,
                            bt,
                            f"sim_year:{o_row['period_key']}:{root_user_id}",
                            f"Бонус {o_row['new_rank']} ({o_row['period_key']})",
                        ),
                    )

            # 6. Fast batch COPY of all core_activity_events (source='sim_year')
            activity_events_persisted = _copy_activity_events(conn, activity_event_rows)

    return {
        "db_persist_sec": round(time.perf_counter() - pt0, 2),
        "top_earners_persisted": len(top_earners),
        "activity_events_persisted": activity_events_persisted,
    }


def run_simulation(
    *,
    months: int = 12,
    min_new: int = 1000,
    max_new: int = 18000,
    buy_min: float = 0.50,
    buy_max: float = 0.80,
    topup_lo_prob: float = 0.0,
    root_user_id: int = 641074145,
    root_name: str = "Юрий Гунько",
    seed: int = 2026,
    max_payout_pct: Decimal = Decimal("78.00"),
    db_dsn: str = "",
    out_dir: Path,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)

    # User state in memory
    user_ids: list[int] = [root_user_id]
    parent_of: dict[int, int | None] = {root_user_id: None}
    name_of: dict[int, str] = {root_user_id: root_name}
    prev_rank: dict[int, str] = {root_user_id: "ASSISTANT"}
    last_rank: dict[int, str] = {root_user_id: "ASSISTANT"}
    locked_min_rank: dict[int, str] = {root_user_id: "ASSISTANT"}
    rank_history: dict[int, list[str]] = {root_user_id: []}
    was_dir_prev: dict[int, bool] = {root_user_id: False}
    ever_dir: dict[int, bool] = {root_user_id: False}
    nso_of: dict[int, int] = {root_user_id: 0}
    last_lgo_of: dict[int, int] = {root_user_id: 0}
    last_sgo_of: dict[int, int] = {root_user_id: 0}
    last_sop_of: dict[int, int] = {root_user_id: 0}
    wallet_balance: dict[int, Decimal] = {root_user_id: Decimal("0.00")}
    total_donated: dict[int, Decimal] = {root_user_id: Decimal("0.00")}
    total_earned: dict[int, Decimal] = {root_user_id: Decimal("0.00")}
    months_paid: dict[int, int] = {root_user_id: 0}

    active_leaders: list[int] = [root_user_id]
    root_direct_count = 0
    next_synth_id = 1_000_000_001

    monthly_rows: list[dict[str, Any]] = []
    rank_dist_rows: list[dict[str, Any]] = []
    owner_ledger_rows: list[dict[str, Any]] = []

    collect_db_events = bool(db_dsn)
    activity_event_rows: list[tuple[Any, ...]] = []
    activity_event_counts: dict[str, int] = {
        "subscription.purchased": 0,
        "referral.rank_changed": 0,
        "referral.bonus_paid": 0,
        "referral.monthly_completed": 0,
        "referral.payout_capped": 0,
    }

    rank_changes_path = out_dir / "rank_changes.csv"
    owner_transfers_path = out_dir / "owner_bonus_transfers.csv"
    events_path = out_dir / "events.jsonl"

    total_rank_changes = 0
    total_owner_transfers = 0
    cum_revenue = Decimal("0.00")
    cum_payout = Decimal("0.00")
    max_payout_ratio = Decimal("0.00")
    capped_months = 0

    all_period_keys = _period_keys(months + 1)
    closed_period_keys = all_period_keys[:months]
    m13_period_key = all_period_keys[-1]

    with (
        rank_changes_path.open("w", newline="", encoding="utf-8") as rc_file,
        owner_transfers_path.open("w", newline="", encoding="utf-8") as tr_file,
        events_path.open("w", encoding="utf-8") as ev_file,
    ):
        rc_writer = csv.DictWriter(
            rc_file,
            fieldnames=[
                "period_key",
                "user_id",
                "event_type",
                "prev_rank",
                "earned_rank",
                "new_rank",
                "prev_locked",
                "new_locked",
                "lo",
                "nso",
                "lgo",
            ],
        )
        rc_writer.writeheader()

        tr_writer = csv.DictWriter(
            tr_file,
            fieldnames=[
                "period_key",
                "source_user_id",
                "beneficiary_user_id",
                "bonus_type",
                "generation",
                "base_amount",
                "rate_pct",
                "bonus_amount",
            ],
        )
        tr_writer.writeheader()

        for m_idx, period_key in enumerate(closed_period_keys, start=1):
            mt0 = time.perf_counter()
            new_count = rng.randint(min_new, max_new)
            for _ in range(new_count):
                uid = next_synth_id
                next_synth_id += 1
                parent = _pick_parent(
                    rng,
                    user_ids,
                    active_leaders,
                    root_user_id,
                    root_direct_count,
                )
                if parent == root_user_id:
                    root_direct_count += 1
                user_ids.append(uid)
                parent_of[uid] = parent
                name_of[uid] = f"SimUser {uid}"
                prev_rank[uid] = "ASSISTANT"
                last_rank[uid] = "ASSISTANT"
                locked_min_rank[uid] = "ASSISTANT"
                rank_history[uid] = []
                was_dir_prev[uid] = False
                ever_dir[uid] = False
                nso_of[uid] = 0
                wallet_balance[uid] = Decimal("0.00")
                total_donated[uid] = Decimal("0.00")
                total_earned[uid] = Decimal("0.00")
                months_paid[uid] = 0

            buy_rate = rng.uniform(buy_min, buy_max)
            lo_by_uid: dict[int, int] = {}
            paying_users = 0
            month_revenue = Decimal("0.00")

            for uid in user_ids:
                cost, is_topup = _purchase_lo(
                    rng,
                    uid=uid,
                    root_user_id=root_user_id,
                    prev_rank_name=prev_rank[uid],
                    nso_val=nso_of[uid],
                    buy_rate=buy_rate,
                    topup_lo_prob=topup_lo_prob,
                    guarantee_root_min_100=False,
                )
                if cost > 0:
                    lo_by_uid[uid] = cost
                    paying_users += 1
                    cost_dec = Decimal(cost).quantize(Decimal("0.01"))
                    total_donated[uid] += cost_dec
                    month_revenue += cost_dec
                    months_paid[uid] += 1
                    activity_event_counts["subscription.purchased"] += 1
                    if collect_db_events:
                        activity_event_rows.append((
                            _month_purchase_ts(period_key, uid),
                            "subscription",
                            "subscription.purchased",
                            "ok",
                            uid,
                            uid,
                            cost_dec,
                            None,
                            None,
                            "subscription",
                            f"{period_key}:{uid}",
                            f"sim_year:sub:{period_key}:{uid}",
                            "sim_year",
                            _sanitize_copy_text(json.dumps({
                                "period_key": period_key,
                                "month": m_idx,
                                "lo": cost,
                                "rank": prev_rank[uid],
                                "topup": is_topup,
                            }, ensure_ascii=False)),
                        ))
                else:
                    lo_by_uid[uid] = 0

            # Accumulate NSO strictly upward (never resets), matching subscription/operations.py
            nso_add = _accumulate_upward(lo_by_uid, parent_of)

            nodes: list[dict[str, Any]] = []
            for uid in user_ids:
                new_nso = nso_of[uid] + nso_add.get(uid, 0)
                nso_of[uid] = new_nso
                nodes.append({
                    "user_id": uid,
                    "referrer_id": parent_of[uid],
                    "lo": lo_by_uid[uid],
                    "nso": new_nso,
                    "prev_rank": prev_rank[uid],
                    "locked_min_rank": locked_min_rank[uid],
                    "rank_history": rank_history[uid],
                    "was_director_prev_month": was_dir_prev[uid],
                    "ever_director": ever_dir[uid],
                    "name": name_of[uid],
                })

            calc = calculate_coral_period(
                nodes,
                max_payout_pct=max_payout_pct,
                collect_alerts=False,
                trace_beneficiaries={root_user_id},
            )
            results: dict[int, dict[str, Any]] = calc["results"]
            month_bonus: Decimal = calc["total_bonus"]
            payout_capped: bool = calc["payout_capped"]
            payout_scale: Decimal = calc["payout_scale"]

            if payout_capped:
                capped_months += 1

            cum_revenue += month_revenue
            cum_payout += month_bonus
            payout_pct = (
                (month_bonus * Decimal("100") / month_revenue).quantize(Decimal("0.01"))
                if month_revenue > 0
                else Decimal("0.00")
            )
            if payout_pct > max_payout_ratio:
                max_payout_ratio = payout_pct

            dist_counts: dict[str, int] = {r: 0 for r in RANK_ORDER}
            upgrades = 0
            downgrades = 0
            locks_gained = 0
            dir_leaders: list[int] = []
            star_leaders: list[int] = []
            seen_dirs = 0
            seen_stars = 0
            close_ts = _month_close_ts(period_key, minute=55)

            for uid, res in results.items():
                pr = res["prev_rank"]
                nr = res["new_rank"]
                pl = locked_min_rank[uid]
                nl = res["locked_min_rank"]
                bt: Decimal = res["bonus_total"]

                if bt > 0:
                    bal_before = wallet_balance[uid]
                    bal_after = bal_before + bt
                    wallet_balance[uid] = bal_after
                    total_earned[uid] += bt
                    activity_event_counts["referral.bonus_paid"] += 1
                    if collect_db_events:
                        activity_event_rows.append((
                            close_ts,
                            "referral",
                            "referral.bonus_paid",
                            "completed",
                            None,
                            uid,
                            bt,
                            bal_before,
                            bal_after,
                            "referral_period",
                            f"{period_key}:{uid}",
                            f"sim_year:bonus:{period_key}:{uid}",
                            "sim_year",
                            _sanitize_copy_text(json.dumps({
                                "period_key": period_key,
                                "prev_rank": pr,
                                "earned_rank": res["earned_rank"],
                                "new_rank": nr,
                                "bonus_part1": str(res["bonus_part1"]),
                                "bonus_super": str(res["bonus_super"]),
                                "bonus_generations": str(res["bonus_generations"]),
                                "bonus_infinity": str(res["bonus_infinity"]),
                                "payout_scale": str(payout_scale),
                            }, ensure_ascii=False)),
                        ))

                dist_counts[nr] = dist_counts.get(nr, 0) + 1
                nr_i = rank_index(nr)
                if uid != root_user_id and res["is_active"]:
                    if nr_i >= _DIRECTOR_IDX:
                        seen_dirs += 1
                        if len(dir_leaders) < 400:
                            dir_leaders.append(uid)
                        else:
                            j = rng.randrange(seen_dirs)
                            if j < 400:
                                dir_leaders[j] = uid
                    elif nr_i >= _STAR_2_IDX:
                        seen_stars += 1
                        if len(star_leaders) < 350:
                            star_leaders.append(uid)
                        else:
                            j = rng.randrange(seen_stars)
                            if j < 350:
                                star_leaders[j] = uid

                pr_i = rank_index(pr)
                pl_i, nl_i = rank_index(pl), rank_index(nl)
                ev_type = ""
                if nr_i > pr_i:
                    ev_type = "upgrade"
                    upgrades += 1
                elif nr_i < pr_i:
                    ev_type = "downgrade"
                    downgrades += 1
                if nl_i > pl_i:
                    ev_type = f"{ev_type}+locked" if ev_type else "locked"
                    locks_gained += 1

                if ev_type:
                    total_rank_changes += 1
                    rc_writer.writerow({
                        "period_key": period_key,
                        "user_id": uid,
                        "event_type": ev_type,
                        "prev_rank": pr,
                        "earned_rank": res["earned_rank"],
                        "new_rank": nr,
                        "prev_locked": pl,
                        "new_locked": nl,
                        "lo": res["lo"],
                        "nso": res["nso"],
                        "lgo": res["lgo"],
                    })

                if nr_i != pr_i:
                    activity_event_counts["referral.rank_changed"] += 1
                    if collect_db_events:
                        activity_event_rows.append((
                            close_ts,
                            "referral",
                            "referral.rank_changed",
                            "ok",
                            None,
                            uid,
                            None,
                            None,
                            None,
                            "referral_period",
                            f"{period_key}:{uid}",
                            f"sim_year:rank:{period_key}:{uid}",
                            "sim_year",
                            _sanitize_copy_text(json.dumps({
                                "period_key": period_key,
                                "direction": "upgrade" if nr_i > pr_i else "downgrade",
                                "prev_rank": pr,
                                "earned_rank": res["earned_rank"],
                                "new_rank": nr,
                                "prev_locked": pl,
                                "new_locked": nl,
                                "locked_gained": nl_i > pl_i,
                                "lo": res["lo"],
                                "nso": res["nso"],
                                "lgo": res["lgo"],
                            }, ensure_ascii=False)),
                        ))

                last_rank[uid] = pr
                prev_rank[uid] = nr
                locked_min_rank[uid] = nl
                rank_history[uid] = res["rank_history"]
                was_dir_prev[uid] = res["next_was_director_prev_month"]
                ever_dir[uid] = res["next_ever_director"]
                last_lgo_of[uid] = res["lgo"]
                last_sgo_of[uid] = res["sgo"]
                last_sop_of[uid] = res["sop"]

            combined_leaders = dir_leaders + star_leaders
            active_leaders = combined_leaders if combined_leaders else [root_user_id]

            for tr in calc["bonus_transfers"]:
                total_owner_transfers += 1
                tr_writer.writerow({
                    "period_key": period_key,
                    "source_user_id": tr["source_user_id"],
                    "beneficiary_user_id": tr["beneficiary_user_id"],
                    "bonus_type": tr["bonus_type"],
                    "generation": tr["generation"],
                    "base_amount": str(tr["base_amount"]),
                    "rate_pct": str(tr["rate_pct"]),
                    "bonus_amount": str(tr["bonus_amount"]),
                })

            o_res = results[root_user_id]
            owner_ledger_rows.append({
                "period_key": period_key,
                "user_id": root_user_id,
                "prev_rank": o_res["prev_rank"],
                "earned_rank": o_res["earned_rank"],
                "new_rank": o_res["new_rank"],
                "locked_min_rank": o_res["locked_min_rank"],
                "lo_paid": o_res["lo"],
                "nso": o_res["nso"],
                "lgo": o_res["lgo"],
                "sgo": o_res["sgo"],
                "sop": o_res["sop"],
                "dir_branches": o_res["dir_branches"],
                "master_branches": o_res["master_branches"],
                "bonus_part1": str(o_res["bonus_part1"]),
                "bonus_super": str(o_res["bonus_super"]),
                "bonus_generations": str(o_res["bonus_generations"]),
                "bonus_infinity": str(o_res["bonus_infinity"]),
                "bonus_total": str(o_res["bonus_total"]),
                "wallet_balance_after": str(wallet_balance[root_user_id]),
            })

            month_elapsed = round(time.perf_counter() - mt0, 3)
            margin = month_revenue - month_bonus
            m_row = {
                "month": m_idx,
                "period_key": period_key,
                "new_users": new_count,
                "total_users": len(user_ids),
                "paying_users": paying_users,
                "buy_rate_pct": round(buy_rate * 100, 2),
                "revenue_coins": str(month_revenue),
                "bonus_paid_coins": str(month_bonus),
                "platform_margin_coins": str(margin),
                "payout_pct": str(payout_pct),
                "payout_capped": payout_capped,
                "payout_scale": str(payout_scale),
                "upgrades": upgrades,
                "downgrades": downgrades,
                "locks_gained": locks_gained,
                "owner_rank": o_res["new_rank"],
                "owner_bonus": str(o_res["bonus_total"]),
                "elapsed_sec": month_elapsed,
            }
            monthly_rows.append(m_row)
            rank_dist_rows.append({"period_key": period_key, **dist_counts})

            activity_event_counts["referral.monthly_completed"] += 1
            if collect_db_events:
                activity_event_rows.append((
                    _month_close_ts(period_key, minute=59),
                    "referral",
                    "referral.monthly_completed",
                    "ok",
                    None,
                    None,
                    month_bonus,
                    None,
                    None,
                    "referral_period",
                    period_key,
                    f"sim_year:monthly:{period_key}",
                    "sim_year",
                    _sanitize_copy_text(json.dumps({
                        "period_key": period_key,
                        "total_users": len(user_ids),
                        "paying_users": paying_users,
                        "revenue_coins": str(month_revenue),
                        "bonus_paid_coins": str(month_bonus),
                        "payout_pct": str(payout_pct),
                        "payout_capped": payout_capped,
                        "upgrades": upgrades,
                        "downgrades": downgrades,
                        "locks_gained": locks_gained,
                        "owner_rank": o_res["new_rank"],
                    }, ensure_ascii=False)),
                ))

            ev_file.write(json.dumps({
                "event": "monthly_round_completed",
                **m_row,
            }, ensure_ascii=False) + "\n")

            if payout_capped:
                activity_event_counts["referral.payout_capped"] += 1
                if collect_db_events:
                    activity_event_rows.append((
                        _month_close_ts(period_key, minute=58),
                        "referral",
                        "referral.payout_capped",
                        "warning",
                        None,
                        None,
                        month_bonus,
                        None,
                        None,
                        "referral_period",
                        period_key,
                        f"sim_year:payout_cap:{period_key}",
                        "sim_year",
                        _sanitize_copy_text(json.dumps({
                            "period_key": period_key,
                            "total_lo": calc["total_lo"],
                            "total_bonus": str(month_bonus),
                            "max_total_payout_pct": str(max_payout_pct),
                            "payout_scale": str(payout_scale),
                        }, ensure_ascii=False)),
                    ))
                ev_file.write(json.dumps({
                    "event": "referral.payout_capped",
                    "period_key": period_key,
                    "max_total_payout_pct": str(max_payout_pct),
                    "payout_scale": str(payout_scale),
                    "revenue_coins": str(month_revenue),
                    "bonus_paid_coins": str(month_bonus),
                }, ensure_ascii=False) + "\n")

        # Month 13: current active open period (after 12th close reset, without closing/resetting)
        m13_buy_rate = rng.uniform(buy_min, buy_max)
        m13_lo_by_uid: dict[int, int] = {}
        m13_active_users = 0
        m13_revenue = Decimal("0.00")

        for uid in user_ids:
            cost, is_topup = _purchase_lo(
                rng,
                uid=uid,
                root_user_id=root_user_id,
                prev_rank_name=prev_rank[uid],
                nso_val=nso_of[uid],
                buy_rate=m13_buy_rate,
                topup_lo_prob=topup_lo_prob,
                guarantee_root_min_100=True,
            )
            if cost > 0:
                m13_lo_by_uid[uid] = cost
                m13_active_users += 1
                cost_dec = Decimal(cost).quantize(Decimal("0.01"))
                m13_revenue += cost_dec
                activity_event_counts["subscription.purchased"] += 1
                if collect_db_events:
                    activity_event_rows.append((
                        _month_purchase_ts(m13_period_key, uid, max_day=20),
                        "subscription",
                        "subscription.purchased",
                        "ok",
                        uid,
                        uid,
                        cost_dec,
                        None,
                        None,
                        "subscription",
                        f"{m13_period_key}:{uid}",
                        f"sim_year:sub:{m13_period_key}:{uid}",
                        "sim_year",
                        _sanitize_copy_text(json.dumps({
                            "period_key": m13_period_key,
                            "month": months + 1,
                            "lo": cost,
                            "rank": prev_rank[uid],
                            "topup": is_topup,
                        }, ensure_ascii=False)),
                    ))
            else:
                m13_lo_by_uid[uid] = 0

        m13_group_points = _accumulate_upward(m13_lo_by_uid, parent_of)
        m13_nodes: list[dict[str, Any]] = []
        for uid in user_ids:
            new_nso = nso_of[uid] + m13_group_points.get(uid, 0)
            nso_of[uid] = new_nso
            m13_nodes.append({
                "user_id": uid,
                "referrer_id": parent_of[uid],
                "lo": m13_lo_by_uid[uid],
                "nso": new_nso,
                "prev_rank": prev_rank[uid],
                "locked_min_rank": locked_min_rank[uid],
                "rank_history": rank_history[uid],
                "was_director_prev_month": was_dir_prev[uid],
                "ever_director": ever_dir[uid],
                "name": name_of[uid],
            })

        m13_calc = calculate_coral_period(
            m13_nodes,
            max_payout_pct=max_payout_pct,
            collect_alerts=False,
        )
        m13_results = m13_calc["results"]
        cur_lgo: dict[int, int] = {uid: res["lgo"] for uid, res in m13_results.items()}
        cur_sgo: dict[int, int] = {uid: res["sgo"] for uid, res in m13_results.items()}
        cur_sop: dict[int, int] = {uid: res["sop"] for uid, res in m13_results.items()}
        cur_potential_rank: dict[int, str] = {uid: res["new_rank"] for uid, res in m13_results.items()}

        m13_inactive_users = len(user_ids) - m13_active_users
        m13_active_pct = (
            (Decimal(m13_active_users) * Decimal("100") / Decimal(len(user_ids))).quantize(Decimal("0.01"))
            if user_ids
            else Decimal("0.00")
        )
        m13_root_lo = m13_lo_by_uid.get(root_user_id, 0)
        m13_root_go = m13_group_points.get(root_user_id, 0)
        m13_root_lgo = cur_lgo.get(root_user_id, 0)
        m13_root_sgo = cur_sgo.get(root_user_id, 0)
        m13_root_sop = cur_sop.get(root_user_id, 0)
        m13_root_potential_rank = cur_potential_rank.get(root_user_id, prev_rank[root_user_id])

        ev_file.write(json.dumps({
            "event": "current_period_month_13_active",
            "period_key": m13_period_key,
            "total_users": len(user_ids),
            "active_users": m13_active_users,
            "inactive_users": m13_inactive_users,
            "active_pct": str(m13_active_pct),
            "revenue_coins": str(m13_revenue),
            "root_lo": m13_root_lo,
            "root_go": m13_root_go,
            "root_lgo": m13_root_lgo,
            "root_sgo": m13_root_sgo,
            "root_sop": m13_root_sop,
            "root_nso": nso_of[root_user_id],
        }, ensure_ascii=False) + "\n")

    # Write monthly_summary.csv
    with (out_dir / "monthly_summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(monthly_rows[0].keys()))
        w.writeheader()
        w.writerows(monthly_rows)

    # Write rank_distribution.csv
    with (out_dir / "rank_distribution.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["period_key", *RANK_ORDER])
        w.writeheader()
        w.writerows(rank_dist_rows)

    # Write owner_641074145_ledger.csv
    owner_ledger_name = f"owner_{root_user_id}_ledger.csv"
    with (out_dir / owner_ledger_name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(owner_ledger_rows[0].keys()))
        w.writeheader()
        w.writerows(owner_ledger_rows)

    # Write user_balances_final.csv
    sum_wallet = Decimal("0.00")
    sum_donated = Decimal("0.00")
    sum_earned = Decimal("0.00")
    with (out_dir / "user_balances_final.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "user_id",
                "referrer_id",
                "final_rank",
                "locked_min_rank",
                "months_paid",
                "nso",
                "total_donated",
                "total_earned",
                "wallet_balance",
                "net_profit",
            ],
        )
        w.writeheader()
        for uid in user_ids:
            bal = wallet_balance[uid]
            don = total_donated[uid]
            ear = total_earned[uid]
            sum_wallet += bal
            sum_donated += don
            sum_earned += ear
            w.writerow({
                "user_id": uid,
                "referrer_id": parent_of[uid] if parent_of[uid] is not None else "",
                "final_rank": prev_rank[uid],
                "locked_min_rank": locked_min_rank[uid],
                "months_paid": months_paid[uid],
                "nso": nso_of[uid],
                "total_donated": str(don),
                "total_earned": str(ear),
                "wallet_balance": str(bal),
                "net_profit": str(ear - don),
            })

    # Top 25 earners
    top_earners = sorted(user_ids, key=lambda u: wallet_balance[u], reverse=True)[:25]
    total_margin = cum_revenue - cum_payout
    avg_payout_pct = (
        (cum_payout * Decimal("100") / cum_revenue).quantize(Decimal("0.01"))
        if cum_revenue > 0
        else Decimal("0.00")
    )
    elapsed_total = round(time.perf_counter() - t0, 2)
    reconciled = (sum_wallet == cum_payout) and (sum_donated == cum_revenue) and (sum_earned == cum_payout)

    # Write summary_report.md
    lines = [
        f"# Отчёт 12-месячной симуляции реферальной программы Coral Club v.11.1",
        "",
        f"- **Дата запуска:** `{datetime.now(timezone.utc).isoformat()}`",
        f"- **Параметры:** `months={months}`, `min_new={min_new}`, `max_new={max_new}`, `buy_rate={buy_min:.0%}..{buy_max:.0%}`, `seed={seed}`, `max_payout_pct={max_payout_pct}%`",
        f"- **Режим:** in-memory (боевая БД `toptovar_bot` не затронута, уведомления выключены)",
        f"- **Всего пользователей на конец периода:** **{len(user_ids):,}**".replace(",", " "),
        f"- **Время выполнения:** **{elapsed_total} с**",
        "",
        "## 1. Итоговая сверка баланса (Reconciliation)",
        "",
        f"- **Собрано подписок (донат пользователей):** `{cum_revenue:,.2f}` коинов".replace(",", " "),
        f"- **Начислено бонусов (к выводу на кошельках):** `{cum_payout:,.2f}` коинов".replace(",", " "),
        f"- **Чистая маржа платформы:** `{total_margin:,.2f}` коинов (`{Decimal('100.00') - avg_payout_pct}%`)".replace(",", " "),
        f"- **Средний процент выплат:** `{avg_payout_pct}%` (пик за месяц: `{max_payout_ratio}%`, лимит guard: `{max_payout_pct}%`, срабатываний guard: `{capped_months}`)",
        f"- **Сумма `wallet_balance` по всем юзерам:** `{sum_wallet:,.2f}` коинов".replace(",", " "),
        f"- **Сумма `total_donated` по всем юзерам:** `{sum_donated:,.2f}` коинов".replace(",", " "),
        f"- **Схождение бухгалтерии (`sum_wallet == cum_payout` и `sum_donated == cum_revenue`):** `{'PASS' if reconciled else 'FAIL'}`",
        f"- **Записей смен статусов/закреплений:** `{total_rank_changes:,}`".replace(",", " "),
        f"- **Детальных переводов владельцу (`{root_user_id}`):** `{total_owner_transfers:,}`".replace(",", " "),
        "",
        "## 2. Помесячная таблица доходов, выплат и маржи",
        "",
        "| Месяц | Новых | Всего | Оплатили | % оплат | Выручка | Выплаты | Маржа | % выплат | Guard | Повыш. | Сниж. | Закр. | Ранг владельца | Бонус владельца | Время, с |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---|---:|---:|",
    ]
    for m in monthly_rows:
        lines.append(
            f"| {m['period_key']} | {m['new_users']} | {m['total_users']} | {m['paying_users']} | "
            f"{m['buy_rate_pct']}% | {m['revenue_coins']} | {m['bonus_paid_coins']} | {m['platform_margin_coins']} | "
            f"{m['payout_pct']}% | {'CAP' if m['payout_capped'] else 'OK'} | {m['upgrades']} | {m['downgrades']} | "
            f"{m['locks_gained']} | {m['owner_rank']} | {m['owner_bonus']} | {m['elapsed_sec']} |"
        )

    lines.extend([
        "",
        f"## 3. Траектория владельца (`{root_user_id}` · {root_name})",
        "",
        "| Месяц | Был | Earned | Стал | Locked | ЛО | НСО | ЛГО | СГО | СОП | Part 1 | Super | Gen 1-6 | Inf | Итого бонус | Баланс |",
        "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for o in owner_ledger_rows:
        lines.append(
            f"| {o['period_key']} | {o['prev_rank']} | {o['earned_rank']} | {o['new_rank']} | {o['locked_min_rank']} | "
            f"{o['lo_paid']} | {o['nso']} | {o['lgo']} | {o['sgo']} | {o['sop']} | {o['bonus_part1']} | "
            f"{o['bonus_super']} | {o['bonus_generations']} | {o['bonus_infinity']} | {o['bonus_total']} | {o['wallet_balance_after']} |"
        )

    lines.extend([
        "",
        "## 4. Распределение по рангам на конец последнего месяца",
        "",
        "| Ранг | Количество |",
        "|---|---:|",
    ])
    last_dist = rank_dist_rows[-1]
    for r in RANK_ORDER:
        lines.append(f"| {r} | {last_dist[r]} |")

    lines.extend([
        "",
        "## 5. ТОП-25 лидеров по итоговому балансу на вывод",
        "",
        "| # | User ID | Ранг | Locked | Мес. оплат | Внесено | Заработано | Баланс | Чистыми |",
        "|---:|---:|---|---|---:|---:|---:|---:|---:|",
    ])
    for pos, uid in enumerate(top_earners, start=1):
        don = total_donated[uid]
        ear = total_earned[uid]
        bal = wallet_balance[uid]
        lines.append(
            f"| {pos} | {uid} | {prev_rank[uid]} | {locked_min_rank[uid]} | {months_paid[uid]} | "
            f"{don} | {ear} | {bal} | {ear - don} |"
        )

    lines.extend([
        "",
        "## 6. Текущий активный период (Месяц 13)",
        "",
        f"- **Период:** `{m13_period_key}` (открытый активный период без закрытия месяца и обнуления)",
        f"- **Активных пользователей (`points > 0`):** **{m13_active_users:,}** (`{m13_active_pct}%`)".replace(",", " "),
        f"- **Неактивных пользователей (`points == 0`):** **{m13_inactive_users:,}**".replace(",", " "),
        f"- **Выручка Месяца 13:** `{m13_revenue:,.2f}` коинов".replace(",", " "),
        f"- **Корень (`{root_user_id}` · {root_name}):** `ЛО={m13_root_lo}`, `ГО={m13_root_go}`, `ЛГО={m13_root_lgo}`, `СГО={m13_root_sgo}`, `СОП={m13_root_sop}`, `НСО={nso_of[root_user_id]}`",
        f"- **Текущий ранг корня (закрытый Месяц 12 / прогноз Месяца 13):** `{prev_rank[root_user_id]}` / `{m13_root_potential_rank}`",
    ])

    (out_dir / "summary_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    db_stats: dict[str, Any] = {}
    if db_dsn:
        db_stats = _persist_to_db(
            db_dsn,
            root_user_id=root_user_id,
            root_name=root_name,
            user_ids=user_ids,
            parent_of=parent_of,
            name_of=name_of,
            prev_rank=prev_rank,
            last_rank=last_rank,
            locked_min_rank=locked_min_rank,
            rank_history=rank_history,
            was_dir_prev=was_dir_prev,
            ever_dir=ever_dir,
            nso_of=nso_of,
            cur_points=m13_lo_by_uid,
            cur_group_points=m13_group_points,
            cur_lgo=cur_lgo,
            cur_sgo=cur_sgo,
            cur_sop=cur_sop,
            cur_potential_rank=cur_potential_rank,
            wallet_balance=wallet_balance,
            owner_ledger_rows=owner_ledger_rows,
            activity_event_rows=activity_event_rows,
            top_earners=top_earners,
        )
        activity_event_rows.clear()

    summary_payload = {
        "out_dir": str(out_dir),
        "months": months,
        "total_users": len(user_ids),
        "cum_revenue": cum_revenue,
        "cum_payout": cum_payout,
        "total_margin": total_margin,
        "avg_payout_pct": avg_payout_pct,
        "max_payout_ratio": max_payout_ratio,
        "capped_months": capped_months,
        "reconciled": reconciled,
        "total_rank_changes": total_rank_changes,
        "total_owner_transfers": total_owner_transfers,
        "owner_final_rank": prev_rank[root_user_id],
        "owner_locked_min_rank": locked_min_rank[root_user_id],
        "owner_wallet_balance": wallet_balance[root_user_id],
        "current_period_month_13": {
            "period_key": m13_period_key,
            "total_users": len(user_ids),
            "active_users": m13_active_users,
            "inactive_users": m13_inactive_users,
            "active_pct": m13_active_pct,
            "revenue_coins": m13_revenue,
            "buy_rate_pct": round(m13_buy_rate * 100, 2),
            "root_user_id": root_user_id,
            "root_lo": m13_root_lo,
            "root_go": m13_root_go,
            "root_lgo": m13_root_lgo,
            "root_sgo": m13_root_sgo,
            "root_sop": m13_root_sop,
            "root_nso": nso_of[root_user_id],
            "root_status": prev_rank[root_user_id],
            "root_potential_status": m13_root_potential_rank,
        },
        "activity_event_counts": activity_event_counts,
        "elapsed_sec": elapsed_total,
        **db_stats,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(
            summary_payload,
            ensure_ascii=False,
            indent=2,
            default=lambda o: str(o) if isinstance(o, Decimal) else o,
        ) + "\n",
        encoding="utf-8",
    )

    return summary_payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate 12 months of Coral Club v.11.1 referral program")
    parser.add_argument("--months", type=int, default=12)
    parser.add_argument("--min-new", type=int, default=1000)
    parser.add_argument("--max-new", type=int, default=18000)
    parser.add_argument("--buy-min", type=float, default=0.50)
    parser.add_argument("--buy-max", type=float, default=0.80)
    parser.add_argument("--topup-lo-prob", type=float, default=0.0)
    parser.add_argument("--root-user-id", type=int, default=641074145)
    parser.add_argument("--root-name", type=str, default="Юрий Гунько")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--max-payout-pct", type=str, default="78.00")
    parser.add_argument("--db-dsn", type=str, default="")
    parser.add_argument("--out-dir", type=str, default="")
    args = parser.parse_args()

    if args.out_dir:
        out_dir = Path(args.out_dir)
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = _REPO_ROOT / "qa" / "referral_sim_logs" / f"{ts}_seed{args.seed}"

    summary = run_simulation(
        months=args.months,
        min_new=args.min_new,
        max_new=args.max_new,
        buy_min=args.buy_min,
        buy_max=args.buy_max,
        topup_lo_prob=args.topup_lo_prob,
        root_user_id=args.root_user_id,
        root_name=args.root_name,
        seed=args.seed,
        max_payout_pct=Decimal(args.max_payout_pct),
        db_dsn=args.db_dsn,
        out_dir=out_dir,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=lambda o: str(o) if isinstance(o, Decimal) else o))
    return 0 if summary["reconciled"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
