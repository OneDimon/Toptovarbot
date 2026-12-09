from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any

from psycopg import Connection


def run_monthly_referral_calculation(
    conn: Connection,
    *,
    period_key: str,
) -> dict[str, Any]:
    """Atomic, idempotent monthly referral rank & bonus calculation.

    - Snapshots all referral rows before mutating (fixes child-before-director bug).
    - Uses Decimal + ROUND_HALF_UP.
    - Credits bonuses to coins_wallet + coin_transactions (and updates referral.balance).
    - Resets POINTS, GROUP_POINTS, and SOP to 0 for the new period.
    """
    idem_key = f"referral.monthly:{period_key}"
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(900001)")
        existing = conn.execute(
            "SELECT response_body FROM core_idempotency WHERE idempotency_key = %s",
            (idem_key,),
        ).fetchone()
        if existing is not None:
            cached = dict(existing["response_body"])
            cached["idempotent_replay"] = True
            return cached

        ranks = conn.execute(
            """
            SELECT rank_name, min_nso, min_lo_month, min_lgo_month,
                   discount_lo_pct, discount_go_min_pct, discount_go_max_pct,
                   subscription_cost, sort_order
            FROM rank_config
            ORDER BY sort_order ASC
            """
        ).fetchall()
        rank_map = {str(r["rank_name"]): r for r in ranks}

        snapshot = conn.execute(
            """
            SELECT user_id, referrer_id,
                   COALESCE(points, 0) AS points,
                   COALESCE(group_points, 0) AS group_points,
                   COALESCE(sop, 0) AS sop,
                   COALESCE(status, 'ASSISTANT') AS status,
                   COALESCE(balance, 0) AS balance
            FROM referral
            ORDER BY id ASC
            """
        ).fetchall()

        children_by_ref: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row in snapshot:
            uid = int(row["user_id"])
            ref_id = row.get("referrer_id")
            if ref_id is not None and int(ref_id) != uid:
                children_by_ref[int(ref_id)].append(row)

        def _calc_rank(sop: int, lo: int, go: int) -> str:
            best = "ASSISTANT"
            best_sort = -1
            for rname, cfg in rank_map.items():
                if (
                    sop >= int(cfg["min_nso"])
                    and lo >= int(cfg["min_lo_month"])
                    and go >= int(cfg["min_lgo_month"])
                ):
                    if int(cfg["sort_order"]) > best_sort:
                        best = rname
                        best_sort = int(cfg["sort_order"])
            return best

        new_ranks: dict[int, str] = {}
        for row in snapshot:
            uid = int(row["user_id"])
            new_ranks[uid] = _calc_rank(int(row["sop"]), int(row["points"]), int(row["group_points"]))

        total_bonus = Decimal("0.00")
        processed = 0

        for row in snapshot:
            uid = int(row["user_id"])
            lo = Decimal(row["points"])
            go = Decimal(row["group_points"])
            cur_rank = str(row["status"] or "ASSISTANT")
            new_rank = new_ranks[uid]

            bonus = Decimal("0.00")
            if new_rank in rank_map and new_rank != "ASSISTANT":
                cfg = rank_map[new_rank]
                disc_lo = Decimal(cfg["discount_lo_pct"])
                disc_go = Decimal(cfg["discount_go_min_pct"])
                bonus = (
                    (lo * disc_lo / Decimal("100")) + (go * disc_go / Decimal("100"))
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            director_bonus = Decimal("0.00")
            if new_rank == "DIRECTOR" and "DIRECTOR" in rank_map:
                max_child_go_pct = Decimal("0")
                max_child_go = Decimal("0")
                for child in children_by_ref.get(uid, []):
                    c_uid = int(child["user_id"])
                    c_rank = new_ranks.get(c_uid, "ASSISTANT")
                    if c_rank in rank_map:
                        c_pct = Decimal(rank_map[c_rank]["discount_go_max_pct"])
                        c_go = Decimal(child["group_points"])
                        if c_pct > max_child_go_pct:
                            max_child_go_pct = c_pct
                            max_child_go = c_go
                dir_pct = Decimal(rank_map["DIRECTOR"]["discount_go_max_pct"])
                diff_pct = dir_pct - max_child_go_pct
                if diff_pct > 0 and max_child_go > 0:
                    director_bonus = (max_child_go * diff_pct / Decimal("100")).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )

            user_total_bonus = bonus + director_bonus
            if user_total_bonus > 0:
                conn.execute(
                    """
                    INSERT INTO coins_wallet (user_id, coins_balance)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id) DO UPDATE
                    SET coins_balance = coins_wallet.coins_balance + EXCLUDED.coins_balance,
                        updated_at = NOW()
                    """,
                    (uid, user_total_bonus),
                )
                conn.execute(
                    """
                    INSERT INTO coin_transactions (
                        user_id, type, coins_amount, payment_method, payment_id,
                        status, description, completed_at
                    )
                    VALUES (%s, 'referral_bonus', %s, 'internal', %s, 'completed', %s, NOW())
                    ON CONFLICT (payment_method, payment_id)
                    WHERE payment_method IS NOT NULL AND payment_id IS NOT NULL
                    DO NOTHING
                    """,
                    (
                        uid,
                        user_total_bonus,
                        f"ref_monthly:{period_key}:{uid}",
                        f"Ежемесячный бонус {new_rank} ({period_key})",
                    ),
                )

            new_ref_balance = int(Decimal(row["balance"]) + user_total_bonus.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            conn.execute(
                """
                UPDATE referral
                SET status = %s,
                    last_status = %s,
                    potential_status = %s,
                    balance = %s,
                    points = 0,
                    group_points = 0,
                    sop = 0
                WHERE user_id = %s
                """,
                (new_rank, cur_rank, new_rank, new_ref_balance, uid),
            )
            total_bonus += user_total_bonus
            processed += 1

        summary = {
            "period_key": period_key,
            "processed": processed,
            "total_bonus": float(total_bonus),
            "idempotent_replay": False,
        }
        conn.execute(
            """
            INSERT INTO core_idempotency (idempotency_key, operation, request_hash, status_code, response_body)
            VALUES (%s, 'referral.monthly', %s, 200, %s::jsonb)
            """,
            (idem_key, period_key, json.dumps(summary)),
        )
        return summary
