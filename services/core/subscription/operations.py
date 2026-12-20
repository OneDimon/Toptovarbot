from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json

from psycopg import Connection

from core.activity_log import record_activity_event
from core.errors import CoreError
from core.subscription.schemas import (
    PurchaseSubscriptionRequest,
    PurchaseSubscriptionResponse,
    SubscriptionStatusDTO,
)

DAY_PRICE = Decimal("2")
FALLBACK_MONTH_PRICES = {
    "ASSISTANT": Decimal("20"),
    "STAR_1": Decimal("20"),
    "STAR_2": Decimal("25"),
    "STAR_3": Decimal("40"),
    "DIRECTOR": Decimal("70"),
    "SILVER_DIRECTOR": Decimal("70"),
    "GOLD_DIRECTOR": Decimal("80"),
    "EMERALD_DIRECTOR": Decimal("90"),
    "DIAMOND_DIRECTOR": Decimal("100"),
    "DIAMOND_PLUS": Decimal("110"),
    "BRONZE_MASTER": Decimal("120"),
    "SILVER_MASTER": Decimal("140"),
    "GOLD_MASTER": Decimal("160"),
    "PLATINUM_MASTER": Decimal("180"),
    "STAR_MASTER": Decimal("200"),
}


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _resolve_rank_and_month_price(conn: Connection, user_id: int) -> tuple[str, Decimal]:
    ref = conn.execute(
        """
        SELECT COALESCE(potential_status, status, 'ASSISTANT') AS rank
        FROM referral
        WHERE user_id = %s
        LIMIT 1
        """,
        (user_id,),
    ).fetchone()
    rank = str(ref["rank"]) if ref and ref.get("rank") else "ASSISTANT"

    cfg = conn.execute(
        "SELECT subscription_cost FROM rank_config WHERE rank_name = %s LIMIT 1",
        (rank,),
    ).fetchone()
    if cfg and cfg.get("subscription_cost") and Decimal(cfg["subscription_cost"]) > 0:
        return rank, Decimal(cfg["subscription_cost"])
    return rank, FALLBACK_MONTH_PRICES.get(rank, Decimal("20"))


def get_subscription_status(
    conn: Connection,
    user_id: int,
    *,
    now: datetime | None = None,
) -> SubscriptionStatusDTO:
    current_time = _to_utc(now) or datetime.now(timezone.utc)
    user_row = conn.execute(
        "SELECT subscription, date_end_subscription FROM users WHERE user_id = %s LIMIT 1",
        (user_id,),
    ).fetchone()
    wallet_row = conn.execute(
        "SELECT coins_balance FROM coins_wallet WHERE user_id = %s LIMIT 1",
        (user_id,),
    ).fetchone()
    rank, month_price = _resolve_rank_and_month_price(conn, user_id)

    sub_flag = bool(user_row["subscription"]) if user_row else False
    end_dt = _to_utc(user_row["date_end_subscription"]) if user_row else None
    active = sub_flag and (end_dt is None or end_dt > current_time)
    days_left = 0
    if active and end_dt is not None:
        days_left = max(0, int((end_dt - current_time).total_seconds() // 86400) + 1)

    balance = Decimal(wallet_row["coins_balance"]) if wallet_row else Decimal("0")
    return SubscriptionStatusDTO(
        user_id=user_id,
        active=active,
        date_end_subscription=end_dt.isoformat() if end_dt else None,
        days_left=days_left,
        rank=rank,
        day_price=float(DAY_PRICE),
        month_price=float(month_price),
        coins_balance=float(balance),
    )


def purchase_subscription(
    conn: Connection,
    *,
    user_id: int,
    payload: PurchaseSubscriptionRequest,
    idempotency_key: str,
    now: datetime | None = None,
) -> PurchaseSubscriptionResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)

    current_time = _to_utc(now) or datetime.now(timezone.utc)
    scoped_key = hashlib.sha256(
        f"subscription.purchase:{user_id}:{idempotency_key}".encode("utf-8")
    ).hexdigest()
    request_hash = hashlib.sha256(
        json.dumps(
            {"user_id": user_id, "plan": payload.plan, "expected_price": str(payload.expected_price)},
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        existing_idem = conn.execute(
            """
            SELECT request_hash, response_body
            FROM core_idempotency
            WHERE idempotency_key = %s
            """,
            (scoped_key,),
        ).fetchone()
        if existing_idem is not None:
            if existing_idem["request_hash"] != request_hash:
                record_activity_event(
                    conn,
                    event_category="subscription",
                    event_name="subscription.rejected",
                    status="rejected",
                    actor_user_id=user_id,
                    subject_user_id=user_id,
                    amount_coins=payload.expected_price,
                    entity_type="subscription",
                    idempotency_key=scoped_key[:64],
                    metadata={"reason": "idempotency_conflict", "plan": payload.plan},
                    independent=True,
                )
                raise CoreError("idempotency_conflict", "Idempotency-Key already used with different payload", 409)
            cached = dict(existing_idem["response_body"])
            cached["idempotent_replay"] = True
            record_activity_event(
                conn,
                event_category="subscription",
                event_name="subscription.replay",
                status="replay",
                actor_user_id=user_id,
                subject_user_id=user_id,
                amount_coins=cached.get("price"),
                entity_type="subscription",
                entity_id=str(cached["transaction_id"]) if cached.get("transaction_id") is not None else None,
                idempotency_key=scoped_key[:64],
                metadata={"plan": payload.plan},
                independent=True,
            )
            return PurchaseSubscriptionResponse.model_validate(cached)

        rank, month_price = _resolve_rank_and_month_price(conn, user_id)
        price = DAY_PRICE if payload.plan == "day" else month_price
        if Decimal(payload.expected_price) != price:
            record_activity_event(
                conn,
                event_category="subscription",
                event_name="subscription.rejected",
                status="rejected",
                actor_user_id=user_id,
                subject_user_id=user_id,
                amount_coins=price,
                entity_type="subscription",
                idempotency_key=scoped_key[:64],
                metadata={
                    "reason": "price_changed",
                    "plan": payload.plan,
                    "rank": rank,
                    "expected_price": float(payload.expected_price),
                    "current_price": float(price),
                },
                independent=True,
            )
            raise CoreError(
                "price_changed",
                f"Цена подписки изменилась: актуальная цена {price} коинов",
                409,
                details={
                    "expected_price": float(payload.expected_price),
                    "current_price": float(price),
                },
            )

        conn.execute(
            "INSERT INTO coins_wallet (user_id, coins_balance) VALUES (%s, 0) ON CONFLICT (user_id) DO NOTHING",
            (user_id,),
        )
        wallet = conn.execute(
            "SELECT coins_balance FROM coins_wallet WHERE user_id = %s FOR UPDATE",
            (user_id,),
        ).fetchone()
        balance = Decimal(wallet["coins_balance"]) if wallet else Decimal("0")
        if balance < price:
            record_activity_event(
                conn,
                event_category="subscription",
                event_name="subscription.rejected",
                status="rejected",
                actor_user_id=user_id,
                subject_user_id=user_id,
                amount_coins=price,
                balance_before=balance,
                balance_after=balance,
                entity_type="subscription",
                idempotency_key=scoped_key[:64],
                metadata={
                    "reason": "insufficient_balance",
                    "plan": payload.plan,
                    "rank": rank,
                    "balance": float(balance),
                    "price": float(price),
                },
                independent=True,
            )
            raise CoreError("insufficient_balance", "Недостаточно коинов на балансе", 409)

        updated_wallet = conn.execute(
            """
            UPDATE coins_wallet
            SET coins_balance = coins_balance - %s,
                updated_at = NOW()
            WHERE user_id = %s
            RETURNING coins_balance
            """,
            (price, user_id),
        ).fetchone()
        new_balance = Decimal(updated_wallet["coins_balance"])

        tx = conn.execute(
            """
            INSERT INTO coin_transactions (
                user_id, type, coins_amount, payment_method, payment_id,
                status, description, completed_at
            )
            VALUES (%s, 'subscription', %s, 'internal', %s, 'completed', %s, NOW())
            RETURNING id
            """,
            (
                user_id,
                -price,
                f"sub:{user_id}:{scoped_key[:24]}",
                f"Подписка ({payload.plan}): {price} коинов",
            ),
        ).fetchone()
        tx_id = int(tx["id"])

        user_row = conn.execute(
            "SELECT subscription, date_end_subscription FROM users WHERE user_id = %s FOR UPDATE",
            (user_id,),
        ).fetchone()
        existing_active = bool(user_row["subscription"]) if user_row else False
        existing_end = _to_utc(user_row["date_end_subscription"]) if user_row else None
        extended = bool(existing_active and existing_end is not None and existing_end > current_time)
        base_dt = existing_end if extended and existing_end is not None else current_time
        delta = timedelta(days=1) if payload.plan == "day" else timedelta(days=30)
        new_end = base_dt + delta
        new_end_naive = new_end.astimezone(timezone.utc).replace(tzinfo=None)

        conn.execute(
            """
            UPDATE users
            SET subscription = TRUE,
                date_end_subscription = %s
            WHERE user_id = %s
            """,
            (new_end_naive, user_id),
        )

        ref_row = conn.execute(
            "SELECT referrer_id FROM referral WHERE user_id = %s LIMIT 1",
            (user_id,),
        ).fetchone()
        if ref_row is not None:
            pts = int(price)
            conn.execute(
                """
                WITH RECURSIVE upline AS (
                    SELECT user_id, referrer_id, ARRAY[user_id]::bigint[] AS path, 0 AS depth
                    FROM referral
                    WHERE user_id = %s

                    UNION ALL

                    SELECT r.user_id, r.referrer_id, u.path || r.user_id, u.depth + 1
                    FROM referral r
                    JOIN upline u ON r.user_id = u.referrer_id
                    WHERE u.referrer_id IS NOT NULL
                      AND r.user_id <> u.user_id
                      AND NOT (r.user_id = ANY(u.path))
                      AND u.depth < 100
                )
                UPDATE referral r
                SET points = CASE WHEN r.user_id = %s THEN COALESCE(r.points, 0) + %s ELSE COALESCE(r.points, 0) END,
                    group_points = COALESCE(r.group_points, 0) + %s,
                    sop = COALESCE(r.sop, 0) + %s,
                    nso = COALESCE(r.nso, 0) + %s
                FROM upline u
                WHERE r.user_id = u.user_id
                """,
                (user_id, user_id, pts, pts, pts, pts),
            )
            sponsor_id = ref_row.get("referrer_id")
            if sponsor_id is not None and int(sponsor_id) != user_id:
                conn.execute(
                    """
                    INSERT INTO core_outbox (event_type, aggregate_type, aggregate_id, payload)
                    VALUES ('subscription.purchased', 'subscription', %s, %s::jsonb)
                    """,
                    (
                        str(tx_id),
                        json.dumps(
                            {
                                "user_id": user_id,
                                "sponsor_id": int(sponsor_id),
                                "plan": payload.plan,
                                "price": float(price),
                                "date_end_subscription": new_end.isoformat(),
                            }
                        ),
                    ),
                )

        response = PurchaseSubscriptionResponse(
            plan=payload.plan,
            price=float(price),
            coins_balance=float(new_balance),
            date_end_subscription=new_end.isoformat(),
            extended=extended,
            transaction_id=tx_id,
            idempotent_replay=False,
        )
        conn.execute(
            """
            INSERT INTO core_idempotency (idempotency_key, operation, request_hash, status_code, response_body)
            VALUES (%s, 'subscription.purchase', %s, 200, %s::jsonb)
            """,
            (scoped_key, request_hash, json.dumps(response.model_dump(mode="json"))),
        )
        record_activity_event(
            conn,
            event_category="subscription",
            event_name="subscription.extended" if extended else "subscription.purchased",
            status="ok",
            actor_user_id=user_id,
            subject_user_id=user_id,
            amount_coins=price,
            balance_before=balance,
            balance_after=new_balance,
            entity_type="subscription",
            entity_id=str(tx_id),
            idempotency_key=scoped_key[:64],
            metadata={"plan": payload.plan, "rank": rank, "extended": extended},
            independent=False,
        )
        return response
