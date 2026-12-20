from decimal import Decimal
import hashlib
import os
from typing import Any, Callable

from psycopg import Connection

from core.activity_log import record_activity_event
from core.errors import CoreError
from core.payments.interface import PaymentService


def _ensure_stub_mode() -> None:
    mode = os.getenv("CORE_PAYMENT_MODE", "stub").strip().lower()
    if mode != "stub":
        raise CoreError(
            code="payment_stub_disabled",
            message="Payment stub is disabled in current mode",
            status_code=403,
        )


def _get_balance(conn: Connection, user_id: int) -> Decimal:
    wallet = conn.execute(
        "SELECT coins_balance FROM coins_wallet WHERE user_id = %s",
        (user_id,),
    ).fetchone()
    return Decimal(wallet["coins_balance"]) if wallet else Decimal("0")


def process_stub_payment_event(
    conn: Connection,
    *,
    user_id: int,
    payment_method: str,
    payment_id: str,
    amount: Decimal,
    status: str,
    description: str | None = None,
    rub_amount: Decimal | None = None,
    yuan_rate: Decimal | None = None,
    before_wallet_hook: Callable[[], None] | None = None,
) -> dict[str, Any]:
    _ensure_stub_mode()
    if amount <= 0:
        raise CoreError("invalid_amount", "Amount must be positive", 400)
    if status not in {"pending", "completed", "failed", "cancelled", "refunded"}:
        raise CoreError("invalid_status", f"Unsupported payment status: {status}", 400)
    if not payment_method.strip() or not payment_id.strip():
        raise CoreError("invalid_payment_id", "payment_method and payment_id are required", 400)

    lock_key = int.from_bytes(
        hashlib.sha256(f"{payment_method}:{payment_id}".encode("utf-8")).digest()[:8],
        "big",
        signed=True,
    )

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock_key,))
        existing = conn.execute(
            """
            SELECT id, user_id, coins_amount, rub_amount, yuan_rate, payment_method, payment_id, status
            FROM coin_transactions
            WHERE payment_method = %s AND payment_id = %s
            FOR UPDATE
            """,
            (payment_method, payment_id),
        ).fetchone()

        if existing is not None:
            if int(existing["user_id"]) != user_id:
                record_activity_event(
                    conn,
                    event_category="topup",
                    event_name="topup.rejected",
                    status="rejected",
                    actor_user_id=user_id,
                    subject_user_id=int(existing["user_id"]),
                    amount_coins=amount,
                    amount_rub=rub_amount if rub_amount is not None else existing.get("rub_amount"),
                    entity_type="topup",
                    entity_id=payment_id,
                    idempotency_key=f"{payment_method}:{payment_id}"[:64],
                    metadata={
                        "reason": "forbidden",
                        "payment_method": payment_method,
                        "payment_id": payment_id,
                        "transaction_id": existing["id"],
                        "current_status": existing["status"],
                        "target_status": status,
                    },
                    independent=True,
                )
                raise CoreError("forbidden", "Чужой платёж", 403)
            current_status = existing["status"]
            if current_status == status:
                bal = _get_balance(conn, user_id)
                record_activity_event(
                    conn,
                    event_category="topup",
                    event_name="topup.replay",
                    status="replay",
                    actor_user_id=user_id,
                    subject_user_id=user_id,
                    amount_coins=existing["coins_amount"],
                    amount_rub=existing.get("rub_amount"),
                    balance_before=bal,
                    balance_after=bal,
                    entity_type="topup",
                    entity_id=payment_id,
                    idempotency_key=f"{payment_method}:{payment_id}:{status}"[:64],
                    metadata={
                        "payment_method": payment_method,
                        "payment_id": payment_id,
                        "transaction_id": existing["id"],
                        "status": current_status,
                    },
                    independent=True,
                )
                return {
                    "transaction_id": existing["id"],
                    "status": current_status,
                    "coins_balance": str(bal),
                    "idempotent_replay": True,
                }

            if current_status == "pending" and status in {"completed", "failed", "cancelled"}:
                conn.execute(
                    """
                    UPDATE coin_transactions
                    SET status = %s,
                        completed_at = CASE WHEN %s = 'completed' THEN NOW() ELSE completed_at END
                    WHERE id = %s
                    """,
                    (status, status, existing["id"]),
                )
                if status == "completed":
                    conn.execute(
                        "INSERT INTO coins_wallet (user_id, coins_balance) VALUES (%s, 0) ON CONFLICT (user_id) DO NOTHING",
                        (user_id,),
                    )
                    wallet_before = conn.execute(
                        "SELECT coins_balance FROM coins_wallet WHERE user_id = %s FOR UPDATE",
                        (user_id,),
                    ).fetchone()
                    balance_before = Decimal(wallet_before["coins_balance"]) if wallet_before else Decimal("0")
                    wallet = conn.execute(
                        """
                        INSERT INTO coins_wallet (user_id, coins_balance)
                        VALUES (%s, %s)
                        ON CONFLICT (user_id) DO UPDATE
                        SET coins_balance = coins_wallet.coins_balance + EXCLUDED.coins_balance,
                            updated_at = NOW()
                        RETURNING coins_balance
                        """,
                        (user_id, existing["coins_amount"]),
                    ).fetchone()
                    bal = Decimal(wallet["coins_balance"])
                    event_name = "topup.completed"
                    event_status = "ok"
                else:
                    bal = _get_balance(conn, user_id)
                    balance_before = bal
                    event_name = f"topup.{status}"
                    event_status = "failed"
                record_activity_event(
                    conn,
                    event_category="topup",
                    event_name=event_name,
                    status=event_status,
                    actor_user_id=user_id,
                    subject_user_id=user_id,
                    amount_coins=existing["coins_amount"],
                    amount_rub=existing.get("rub_amount"),
                    balance_before=balance_before,
                    balance_after=bal,
                    entity_type="topup",
                    entity_id=payment_id,
                    idempotency_key=f"{payment_method}:{payment_id}:{status}"[:64],
                    metadata={
                        "payment_method": payment_method,
                        "payment_id": payment_id,
                        "transaction_id": existing["id"],
                    },
                    independent=False,
                )
                return {
                    "transaction_id": existing["id"],
                    "status": status,
                    "coins_balance": str(bal),
                    "idempotent_replay": False,
                }

            if current_status == "completed" and status == "refunded":
                wallet = conn.execute(
                    "SELECT coins_balance FROM coins_wallet WHERE user_id = %s FOR UPDATE",
                    (user_id,),
                ).fetchone()
                current_bal = Decimal(wallet["coins_balance"]) if wallet else Decimal("0")
                tx_coins = Decimal(existing["coins_amount"])
                if current_bal < tx_coins:
                    record_activity_event(
                        conn,
                        event_category="topup",
                        event_name="topup.rejected",
                        status="rejected",
                        actor_user_id=user_id,
                        subject_user_id=user_id,
                        amount_coins=tx_coins,
                        amount_rub=existing.get("rub_amount"),
                        balance_before=current_bal,
                        balance_after=current_bal,
                        entity_type="topup",
                        entity_id=payment_id,
                        idempotency_key=f"{payment_method}:{payment_id}:{status}"[:64],
                        metadata={
                            "reason": "insufficient_balance",
                            "payment_method": payment_method,
                            "payment_id": payment_id,
                            "transaction_id": existing["id"],
                            "current_status": current_status,
                            "target_status": status,
                        },
                        independent=True,
                    )
                    raise CoreError("insufficient_balance", "Недостаточно средств для возврата", 409)
                updated_wallet = conn.execute(
                    """
                    UPDATE coins_wallet
                    SET coins_balance = coins_balance - %s,
                        updated_at = NOW()
                    WHERE user_id = %s
                    RETURNING coins_balance
                    """,
                    (tx_coins, user_id),
                ).fetchone()
                new_bal = Decimal(updated_wallet["coins_balance"])
                conn.execute(
                    "UPDATE coin_transactions SET status = 'refunded' WHERE id = %s",
                    (existing["id"],),
                )
                orig_rub = existing.get("rub_amount")
                refund_rub = -Decimal(orig_rub) if orig_rub is not None else None
                conn.execute(
                    """
                    INSERT INTO coin_transactions (
                        user_id, type, coins_amount, rub_amount, yuan_rate,
                        payment_method, payment_id, status, description, completed_at
                    )
                    VALUES (%s, 'refund_stub', %s, %s, %s, %s, %s, 'refunded', %s, NOW())
                    ON CONFLICT (payment_method, payment_id)
                    WHERE payment_method IS NOT NULL AND payment_id IS NOT NULL
                    DO NOTHING
                    """,
                    (
                        user_id,
                        -tx_coins,
                        refund_rub,
                        existing.get("yuan_rate"),
                        payment_method,
                        f"{payment_id}:refund",
                        description or f"Возврат платежа {payment_id}",
                    ),
                )
                record_activity_event(
                    conn,
                    event_category="topup",
                    event_name="topup.refunded",
                    status="ok",
                    actor_user_id=user_id,
                    subject_user_id=user_id,
                    amount_coins=tx_coins,
                    amount_rub=orig_rub,
                    balance_before=current_bal,
                    balance_after=new_bal,
                    entity_type="topup",
                    entity_id=payment_id,
                    idempotency_key=f"{payment_method}:{payment_id}:{status}"[:64],
                    metadata={
                        "payment_method": payment_method,
                        "payment_id": payment_id,
                        "transaction_id": existing["id"],
                    },
                    independent=False,
                )
                return {
                    "transaction_id": existing["id"],
                    "status": "refunded",
                    "coins_balance": str(new_bal),
                    "idempotent_replay": False,
                }

            record_activity_event(
                conn,
                event_category="topup",
                event_name="topup.rejected",
                status="rejected",
                actor_user_id=user_id,
                subject_user_id=user_id,
                amount_coins=existing["coins_amount"],
                amount_rub=existing.get("rub_amount"),
                entity_type="topup",
                entity_id=payment_id,
                idempotency_key=f"{payment_method}:{payment_id}:{status}"[:64],
                metadata={
                    "reason": "invalid_payment_transition",
                    "current_status": current_status,
                    "target_status": status,
                    "payment_method": payment_method,
                    "payment_id": payment_id,
                    "transaction_id": existing["id"],
                },
                independent=True,
            )
            raise CoreError(
                "invalid_payment_transition",
                f"Нельзя перевести платёж из статуса {current_status} в {status}",
                409,
            )

        tx_type = "topup_stub"
        tx_row = conn.execute(
            """
            INSERT INTO coin_transactions (
                user_id, type, coins_amount, rub_amount, yuan_rate,
                payment_method, payment_id, status, description, completed_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, CASE WHEN %s = 'completed' THEN NOW() ELSE NULL END)
            RETURNING id, status
            """,
            (
                user_id,
                tx_type,
                amount,
                rub_amount,
                yuan_rate,
                payment_method,
                payment_id,
                status,
                description,
                status,
            ),
        ).fetchone()

        if before_wallet_hook is not None:
            before_wallet_hook()

        if status == "completed":
            conn.execute(
                "INSERT INTO coins_wallet (user_id, coins_balance) VALUES (%s, 0) ON CONFLICT (user_id) DO NOTHING",
                (user_id,),
            )
            wallet_before = conn.execute(
                "SELECT coins_balance FROM coins_wallet WHERE user_id = %s FOR UPDATE",
                (user_id,),
            ).fetchone()
            balance_before = Decimal(wallet_before["coins_balance"]) if wallet_before else Decimal("0")
            wallet = conn.execute(
                """
                INSERT INTO coins_wallet (user_id, coins_balance)
                VALUES (%s, %s)
                ON CONFLICT (user_id) DO UPDATE
                SET coins_balance = coins_wallet.coins_balance + EXCLUDED.coins_balance,
                    updated_at = NOW()
                RETURNING coins_balance
                """,
                (user_id, amount),
            ).fetchone()
            balance_after = Decimal(wallet["coins_balance"])
            event_name = "topup.completed"
            event_status = "ok"
        else:
            conn.execute(
                """
                INSERT INTO coins_wallet (user_id, coins_balance)
                VALUES (%s, 0)
                ON CONFLICT (user_id) DO NOTHING
                """,
                (user_id,),
            )
            wallet = conn.execute(
                "SELECT coins_balance FROM coins_wallet WHERE user_id = %s",
                (user_id,),
            ).fetchone()
            balance_before = Decimal(wallet["coins_balance"]) if wallet else Decimal("0")
            balance_after = balance_before
            if status == "pending":
                event_name = "topup.created"
                event_status = "pending"
            elif status in {"failed", "cancelled"}:
                event_name = f"topup.{status}"
                event_status = "failed"
            else:
                event_name = "topup.refunded"
                event_status = "ok"

        record_activity_event(
            conn,
            event_category="topup",
            event_name=event_name,
            status=event_status,
            actor_user_id=user_id,
            subject_user_id=user_id,
            amount_coins=amount,
            amount_rub=rub_amount,
            balance_before=balance_before,
            balance_after=balance_after,
            entity_type="topup",
            entity_id=payment_id,
            idempotency_key=f"{payment_method}:{payment_id}:{status}"[:64],
            metadata={
                "payment_method": payment_method,
                "payment_id": payment_id,
                "transaction_id": tx_row["id"],
            },
            independent=False,
        )

        return {
            "transaction_id": tx_row["id"],
            "status": tx_row["status"],
            "coins_balance": str(balance_after),
            "idempotent_replay": False,
        }


class StubPaymentService(PaymentService):
    def handle_event(
        self,
        conn: Connection,
        *,
        user_id: int,
        payment_method: str,
        payment_id: str,
        amount: Decimal,
        status: str,
        description: str | None = None,
        rub_amount: Decimal | None = None,
        yuan_rate: Decimal | None = None,
        before_wallet_hook: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        return process_stub_payment_event(
            conn,
            user_id=user_id,
            payment_method=payment_method,
            payment_id=payment_id,
            amount=amount,
            status=status,
            description=description,
            rub_amount=rub_amount,
            yuan_rate=yuan_rate,
            before_wallet_hook=before_wallet_hook,
        )
