from decimal import Decimal
from typing import Any, Callable

from psycopg import Connection

from core.errors import CoreError
from core.payments.interface import PaymentService


def _ensure_stub_mode() -> None:
    import os

    mode = os.getenv("CORE_PAYMENT_MODE", "stub").strip().lower()
    if mode != "stub":
        raise CoreError(
            code="payment_stub_disabled",
            message="Payment stub is disabled in current mode",
            status_code=403,
        )


def process_stub_payment_event(
    conn: Connection,
    *,
    user_id: int,
    payment_method: str,
    payment_id: str,
    amount: Decimal,
    status: str,
    description: str | None = None,
    before_wallet_hook: Callable[[], None] | None = None,
) -> dict[str, Any]:
    _ensure_stub_mode()
    if amount <= 0:
        raise CoreError("invalid_amount", "Amount must be positive", 400)
    if status not in {"completed", "failed", "cancelled", "refunded"}:
        raise CoreError("invalid_status", f"Unsupported payment status: {status}", 400)
    if not payment_method.strip() or not payment_id.strip():
        raise CoreError("invalid_payment_id", "payment_method and payment_id are required", 400)

    import hashlib

    lock_key = int.from_bytes(
        hashlib.sha256(f"{payment_method}:{payment_id}".encode("utf-8")).digest()[:8],
        "big",
        signed=True,
    )

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock_key,))
        existing = conn.execute(
            """
            SELECT id, user_id, coins_amount, payment_method, payment_id, status
            FROM coin_transactions
            WHERE payment_method = %s AND payment_id = %s
            FOR UPDATE
            """,
            (payment_method, payment_id),
        ).fetchone()

        if existing is not None:
            wallet = conn.execute(
                "SELECT coins_balance FROM coins_wallet WHERE user_id = %s",
                (user_id,),
            ).fetchone()
            return {
                "transaction_id": existing["id"],
                "status": existing["status"],
                "coins_balance": str(wallet["coins_balance"] if wallet else Decimal("0")),
                "idempotent_replay": True,
            }

        tx_type = "topup_stub"
        tx_row = conn.execute(
            """
            INSERT INTO coin_transactions (
                user_id, type, coins_amount, payment_method, payment_id, status, description,
                completed_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, CASE WHEN %s = 'completed' THEN NOW() ELSE NULL END)
            RETURNING id, status
            """,
            (user_id, tx_type, amount, payment_method, payment_id, status, description, status),
        ).fetchone()

        if before_wallet_hook is not None:
            before_wallet_hook()

        if status == "completed":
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
        else:
            wallet = conn.execute(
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

        return {
            "transaction_id": tx_row["id"],
            "status": tx_row["status"],
            "coins_balance": str(wallet["coins_balance"] if wallet else Decimal("0")),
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
            before_wallet_hook=before_wallet_hook,
        )
