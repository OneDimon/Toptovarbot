#!/usr/bin/env python3
"""Reusable 12-month Coral Club v.11.1 referral program simulator.

Runs strictly in memory against core.referral.coral_rules.calculate_coral_period:
- ZERO writes to production/test databases
- ZERO Telegram or outbox notifications (collect_alerts=False)
- Dense CSV / JSONL / Markdown audit logs for full financial reconciliation.
"""

from __future__ import annotations

import argparse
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
) -> int:
    """Attach new referral realistically so multi-level director/master trees emerge."""
    roll = rng.random()
    if len(user_ids) <= 20:
        return rng.choice(user_ids)
    if roll < 0.08:
        return root_user_id
    if roll < 0.45 and active_leaders:
        return rng.choice(active_leaders)
    if roll < 0.78:
        # Favor earlier/mid-cohort sponsors so deep generations build up organically
        pool_size = max(1, len(user_ids) // 3)
        return user_ids[rng.randrange(pool_size)]
    return user_ids[rng.randrange(len(user_ids))]


def run_simulation(
    *,
    months: int = 12,
    min_new: int = 1000,
    max_new: int = 18000,
    buy_min: float = 0.50,
    buy_max: float = 0.80,
    root_user_id: int = 641074145,
    root_name: str = "Юрий Гунько",
    seed: int = 2026,
    max_payout_pct: Decimal = Decimal("78.00"),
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
    locked_min_rank: dict[int, str] = {root_user_id: "ASSISTANT"}
    rank_history: dict[int, list[str]] = {root_user_id: []}
    was_dir_prev: dict[int, bool] = {root_user_id: False}
    ever_dir: dict[int, bool] = {root_user_id: False}
    nso_of: dict[int, int] = {root_user_id: 0}
    wallet_balance: dict[int, Decimal] = {root_user_id: Decimal("0.00")}
    total_donated: dict[int, Decimal] = {root_user_id: Decimal("0.00")}
    total_earned: dict[int, Decimal] = {root_user_id: Decimal("0.00")}
    months_paid: dict[int, int] = {root_user_id: 0}

    active_leaders: list[int] = [root_user_id]
    next_synth_id = 1_000_000_001

    monthly_rows: list[dict[str, Any]] = []
    rank_dist_rows: list[dict[str, Any]] = []
    owner_ledger_rows: list[dict[str, Any]] = []

    rank_changes_path = out_dir / "rank_changes.csv"
    owner_transfers_path = out_dir / "owner_bonus_transfers.csv"
    events_path = out_dir / "events.jsonl"

    total_rank_changes = 0
    total_owner_transfers = 0
    cum_revenue = Decimal("0.00")
    cum_payout = Decimal("0.00")
    max_payout_ratio = Decimal("0.00")
    capped_months = 0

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

        for m_idx, period_key in enumerate(_period_keys(months), start=1):
            mt0 = time.perf_counter()
            new_count = rng.randint(min_new, max_new)
            for _ in range(new_count):
                uid = next_synth_id
                next_synth_id += 1
                parent = _pick_parent(rng, user_ids, active_leaders, root_user_id)
                user_ids.append(uid)
                parent_of[uid] = parent
                name_of[uid] = f"SimUser {uid}"
                prev_rank[uid] = "ASSISTANT"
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
                if uid == root_user_id or rng.random() < buy_rate:
                    cost = RANK_SPECS[prev_rank[uid]].subscription_cost
                    lo_by_uid[uid] = cost
                    paying_users += 1
                    cost_dec = Decimal(cost)
                    total_donated[uid] += cost_dec
                    month_revenue += cost_dec
                    months_paid[uid] += 1
                else:
                    lo_by_uid[uid] = 0

            # Accumulate NSO strictly upward (never resets), matching subscription/operations.py
            nso_add: dict[int, int] = {}
            for uid, lo_val in lo_by_uid.items():
                if lo_val <= 0:
                    continue
                curr: int | None = uid
                seen: set[int] = set()
                while curr is not None and curr not in seen:
                    seen.add(curr)
                    nso_add[curr] = nso_add.get(curr, 0) + lo_val
                    curr = parent_of.get(curr)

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
            new_leaders: list[int] = [root_user_id]

            for uid, res in results.items():
                pr = res["prev_rank"]
                nr = res["new_rank"]
                pl = locked_min_rank[uid]
                nl = res["locked_min_rank"]
                bt: Decimal = res["bonus_total"]

                if bt > 0:
                    wallet_balance[uid] += bt
                    total_earned[uid] += bt

                dist_counts[nr] = dist_counts.get(nr, 0) + 1
                if rank_index(nr) >= rank_index("STAR_2") and len(new_leaders) < 250:
                    new_leaders.append(uid)

                pr_i, nr_i = rank_index(pr), rank_index(nr)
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

                prev_rank[uid] = nr
                locked_min_rank[uid] = nl
                rank_history[uid] = res["rank_history"]
                was_dir_prev[uid] = res["next_was_director_prev_month"]
                ever_dir[uid] = res["next_ever_director"]

            active_leaders = new_leaders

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

            ev_file.write(json.dumps({
                "event": "monthly_round_completed",
                **m_row,
            }, ensure_ascii=False) + "\n")

            if payout_capped:
                ev_file.write(json.dumps({
                    "event": "referral.payout_capped",
                    "period_key": period_key,
                    "max_total_payout_pct": str(max_payout_pct),
                    "payout_scale": str(payout_scale),
                    "revenue_coins": str(month_revenue),
                    "bonus_paid_coins": str(month_bonus),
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

    (out_dir / "summary_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "out_dir": str(out_dir),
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
        "elapsed_sec": elapsed_total,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulate 12 months of Coral Club v.11.1 referral program")
    parser.add_argument("--months", type=int, default=12)
    parser.add_argument("--min-new", type=int, default=1000)
    parser.add_argument("--max-new", type=int, default=18000)
    parser.add_argument("--buy-min", type=float, default=0.50)
    parser.add_argument("--buy-max", type=float, default=0.80)
    parser.add_argument("--root-user-id", type=int, default=641074145)
    parser.add_argument("--root-name", type=str, default="Юрий Гунько")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--max-payout-pct", type=str, default="78.00")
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
        root_user_id=args.root_user_id,
        root_name=args.root_name,
        seed=args.seed,
        max_payout_pct=Decimal(args.max_payout_pct),
        out_dir=out_dir,
    )
    print(json.dumps({k: str(v) if isinstance(v, Decimal) else v for k, v in summary.items()}, ensure_ascii=False, indent=2))
    return 0 if summary["reconciled"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
