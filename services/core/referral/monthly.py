from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any

from psycopg import Connection

from core.activity_log import record_activity_event
from core.notifications import create_user_notification
from core.referral.coral_rules import calculate_coral_period


def run_monthly_referral_calculation(
    conn: Connection,
    *,
    period_key: str,
) -> dict[str, Any]:
    """Atomic, idempotent monthly Coral Club v.11.1 referral rank & bonus calculation.

    - Acquires pg_advisory_xact_lock(900001) and checks core_idempotency.
    - Reads referral_payout_guard.max_total_payout_pct (default 78.00%).
    - Computes all ranks, 3-month locked floor, dynamic compression, Part 1 & Part 2 bonuses,
      78% payout guard, and self/upline notifications.
    - Credits bonuses to coins_wallet + coin_transactions + referral.balance.
    - Writes referral_monthly_snapshots, activity log, user_notifications, and core_outbox.
    - Resets monthly points, group_points, lgo, sgo, sop to 0 while preserving nso untouched.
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

        guard_row = conn.execute(
            "SELECT max_total_payout_pct FROM referral_payout_guard WHERE id = 1"
        ).fetchone()
        max_payout_pct = (
            Decimal(guard_row["max_total_payout_pct"])
            if guard_row and guard_row.get("max_total_payout_pct") is not None
            else Decimal("78.00")
        )

        snapshot = conn.execute(
            """
            SELECT r.user_id,
                   r.referrer_id,
                   COALESCE(r.points, 0) AS points,
                   COALESCE(r.group_points, 0) AS group_points,
                   COALESCE(r.sop, 0) AS sop,
                   COALESCE(r.nso, 0) AS nso,
                   COALESCE(r.lgo, 0) AS lgo,
                   COALESCE(r.sgo, 0) AS sgo,
                   COALESCE(r.status, 'ASSISTANT') AS status,
                   COALESCE(r.locked_min_rank, 'ASSISTANT') AS locked_min_rank,
                   COALESCE(r.rank_history, '[]'::jsonb) AS rank_history,
                   COALESCE(r.was_director_prev_month, FALSE) AS was_director_prev_month,
                   COALESCE(r.ever_director, FALSE) AS ever_director,
                   COALESCE(r.balance, 0) AS balance,
                   u.name AS user_name
            FROM referral r
            LEFT JOIN users u ON u.user_id = r.user_id
            ORDER BY r.id ASC
            """
        ).fetchall()

        nodes: list[dict[str, Any]] = []
        row_by_uid: dict[int, dict[str, Any]] = {}
        for row in snapshot:
            uid = int(row["user_id"])
            raw_hist = row.get("rank_history")
            if isinstance(raw_hist, str):
                rank_history = json.loads(raw_hist or "[]")
            elif isinstance(raw_hist, list):
                rank_history = list(raw_hist)
            else:
                rank_history = []
            raw_nso = int(row["nso"] or 0)
            raw_sop = int(row["sop"] or 0)
            effective_nso = raw_nso if raw_nso > 0 else raw_sop

            row_by_uid[uid] = row
            nodes.append(
                {
                    "user_id": uid,
                    "referrer_id": int(row["referrer_id"]) if row.get("referrer_id") is not None else None,
                    "lo": int(row["points"] or 0),
                    "nso": effective_nso,
                    "prev_rank": str(row["status"] or "ASSISTANT"),
                    "locked_min_rank": str(row["locked_min_rank"] or "ASSISTANT"),
                    "rank_history": rank_history,
                    "was_director_prev_month": bool(row["was_director_prev_month"]),
                    "ever_director": bool(row["ever_director"]),
                    "name": row.get("user_name"),
                }
            )

        calc = calculate_coral_period(nodes, max_payout_pct=max_payout_pct)
        results: dict[int, dict[str, Any]] = calc["results"]
        payout_scale: Decimal = calc["payout_scale"]
        processed = 0

        for uid, res in results.items():
            row = row_by_uid[uid]
            bonus_total: Decimal = res["bonus_total"]

            if bonus_total > 0:
                wallet_row = conn.execute(
                    """
                    INSERT INTO coins_wallet (user_id, coins_balance)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id) DO UPDATE
                    SET coins_balance = coins_wallet.coins_balance + EXCLUDED.coins_balance,
                        updated_at = NOW()
                    RETURNING coins_balance
                    """,
                    (uid, bonus_total),
                ).fetchone()
                balance_after = Decimal(wallet_row["coins_balance"]) if wallet_row else bonus_total
                balance_before = balance_after - bonus_total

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
                        bonus_total,
                        f"ref_monthly:{period_key}:{uid}",
                        f"Ежемесячный бонус {res['new_rank']} ({period_key})",
                    ),
                )

                record_activity_event(
                    conn,
                    event_category="referral",
                    event_name="referral.bonus_paid",
                    status="completed",
                    subject_user_id=uid,
                    amount_coins=bonus_total,
                    balance_before=balance_before,
                    balance_after=balance_after,
                    entity_type="referral_period",
                    entity_id=f"{period_key}:{uid}",
                    idempotency_key=f"ref_monthly:{period_key}:{uid}",
                    source="monthly_job",
                    metadata={
                        "period_key": period_key,
                        "prev_rank": res["prev_rank"],
                        "earned_rank": res["earned_rank"],
                        "new_rank": res["new_rank"],
                        "bonus_part1": float(res["bonus_part1"]),
                        "bonus_super": float(res["bonus_super"]),
                        "bonus_generations": float(res["bonus_generations"]),
                        "bonus_infinity": float(res["bonus_infinity"]),
                        "payout_scale": float(payout_scale),
                    },
                )

            conn.execute(
                """
                INSERT INTO referral_monthly_snapshots (
                    period_key, user_id, prev_rank, earned_rank, new_rank, locked_min_rank,
                    lo, nso, lgo, sgo, sop,
                    bonus_part1, bonus_super, bonus_generations, bonus_infinity, bonus_total,
                    payout_scale
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (period_key, user_id) DO UPDATE SET
                    prev_rank = EXCLUDED.prev_rank,
                    earned_rank = EXCLUDED.earned_rank,
                    new_rank = EXCLUDED.new_rank,
                    locked_min_rank = EXCLUDED.locked_min_rank,
                    lo = EXCLUDED.lo,
                    nso = EXCLUDED.nso,
                    lgo = EXCLUDED.lgo,
                    sgo = EXCLUDED.sgo,
                    sop = EXCLUDED.sop,
                    bonus_part1 = EXCLUDED.bonus_part1,
                    bonus_super = EXCLUDED.bonus_super,
                    bonus_generations = EXCLUDED.bonus_generations,
                    bonus_infinity = EXCLUDED.bonus_infinity,
                    bonus_total = EXCLUDED.bonus_total,
                    payout_scale = EXCLUDED.payout_scale
                """,
                (
                    period_key,
                    uid,
                    res["prev_rank"],
                    res["earned_rank"],
                    res["new_rank"],
                    res["locked_min_rank"],
                    res["lo"],
                    res["nso"],
                    res["lgo"],
                    res["sgo"],
                    res["sop"],
                    res["bonus_part1"],
                    res["bonus_super"],
                    res["bonus_generations"],
                    res["bonus_infinity"],
                    bonus_total,
                    payout_scale,
                ),
            )

            new_ref_balance = int(
                Decimal(row["balance"]) + bonus_total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            )
            conn.execute(
                """
                UPDATE referral
                SET status = %s,
                    last_status = %s,
                    potential_status = %s,
                    balance = %s,
                    points = 0,
                    group_points = 0,
                    lgo = 0,
                    sgo = 0,
                    sop = 0,
                    locked_min_rank = %s,
                    rank_history = %s::jsonb,
                    was_director_prev_month = %s,
                    ever_director = %s
                WHERE user_id = %s
                """,
                (
                    res["new_rank"],
                    res["prev_rank"],
                    res["new_rank"],
                    new_ref_balance,
                    res["locked_min_rank"],
                    json.dumps(res["rank_history"]),
                    res["next_was_director_prev_month"],
                    res["next_ever_director"],
                    uid,
                ),
            )
            processed += 1

        if calc["payout_capped"]:
            record_activity_event(
                conn,
                event_category="referral",
                event_name="referral.payout_capped",
                status="warning",
                entity_type="referral_period",
                entity_id=period_key,
                idempotency_key=f"ref_payout_cap:{period_key}",
                source="monthly_job",
                metadata={
                    "period_key": period_key,
                    "total_lo": calc["total_lo"],
                    "total_bonus": float(calc["total_bonus"]),
                    "max_total_payout_pct": float(max_payout_pct),
                    "payout_scale": float(payout_scale),
                },
            )

        for alert in calc["self_alerts"]:
            create_user_notification(
                conn,
                user_id=int(alert["user_id"]),
                title=str(alert["title"]),
                body=str(alert["body"]),
                category="referral",
                severity=str(alert["severity"]),
                action_url="/referral",
                action_label="Открыть партнёрку",
                payload=dict(alert.get("payload") or {}),
            )
            conn.execute(
                """
                INSERT INTO core_outbox (event_type, aggregate_type, aggregate_id, payload)
                VALUES ('referral.inactivity_alert', 'referral', %s, %s::jsonb)
                """,
                (
                    f"{period_key}:{alert['user_id']}",
                    json.dumps(
                        {
                            "period_key": period_key,
                            "user_id": int(alert["user_id"]),
                            "severity": alert["severity"],
                            "title": alert["title"],
                            "body": alert["body"],
                            **(alert.get("payload") or {}),
                        },
                        ensure_ascii=False,
                    ),
                ),
            )

        for alert in calc["upline_alerts"]:
            create_user_notification(
                conn,
                user_id=int(alert["user_id"]),
                title=str(alert["title"]),
                body=str(alert["body"]),
                category="referral",
                severity=str(alert["severity"]),
                action_url="/referral",
                action_label="Проверить команду",
                payload=dict(alert.get("payload") or {}),
            )
            conn.execute(
                """
                INSERT INTO core_outbox (event_type, aggregate_type, aggregate_id, payload)
                VALUES ('referral.upline_alert', 'referral', %s, %s::jsonb)
                """,
                (
                    f"{period_key}:{alert['user_id']}:{alert['downline_user_id']}",
                    json.dumps(
                        {
                            "period_key": period_key,
                            "user_id": int(alert["user_id"]),
                            "downline_user_id": int(alert["downline_user_id"]),
                            "generation": int(alert["generation"]),
                            "severity": alert["severity"],
                            "title": alert["title"],
                            "body": alert["body"],
                            **(alert.get("payload") or {}),
                        },
                        ensure_ascii=False,
                    ),
                ),
            )

        summary = {
            "period_key": period_key,
            "processed": processed,
            "total_lo": calc["total_lo"],
            "total_bonus": float(calc["total_bonus"]),
            "payout_capped": calc["payout_capped"],
            "payout_scale": float(payout_scale),
            "self_alerts_count": len(calc["self_alerts"]),
            "upline_alerts_count": len(calc["upline_alerts"]),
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
