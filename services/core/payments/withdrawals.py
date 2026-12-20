from decimal import Decimal
import hashlib
import json
import os
from typing import Any

from psycopg import Connection

from core.activity_log import record_activity_event
from core.errors import CoreError

MIN_WITHDRAWAL_COINS = Decimal("10")
WALLET_TYPES = {"usdt_trc20", "usdt_erc20", "btc", "bank_card"}


def _ensure_stub_mode() -> None:
    mode = os.getenv("CORE_PAYMENT_MODE", "stub").strip().lower()
    if mode != "stub":
        raise CoreError(
            "withdrawal_stub_disabled",
            "Вывод средств через заглушку отключён в текущем режиме",
            403,
        )


def _validate_wallet_address(wallet_type: str, address: str) -> str:
    clean = (address or "").strip()
    if len(clean) < 10 or len(clean) > 200:
        raise CoreError(
            "invalid_wallet_address",
            "Некорректные реквизиты (минимум 10 символов)",
            400,
        )
    if wallet_type == "usdt_trc20" and not clean.startswith("T"):
        raise CoreError(
            "invalid_wallet_address",
            "Адрес USDT TRC20 должен начинаться с T",
            400,
        )
    if wallet_type == "usdt_erc20" and not clean.startswith("0x"):
        raise CoreError(
            "invalid_wallet_address",
            "Адрес USDT ERC20 должен начинаться с 0x",
            400,
        )
    if wallet_type == "bank_card":
        digits = clean.replace(" ", "").replace("-", "")
        if not (digits.isdigit() and len(digits) == 16):
            raise CoreError(
                "invalid_wallet_address",
                "Номер карты должен содержать 16 цифр",
                400,
            )
        return digits
    if wallet_type == "btc" and len(clean) < 14:
        raise CoreError(
            "invalid_wallet_address",
            "Некорректный Bitcoin-адрес (минимум 14 символов)",
            400,
        )
    return clean


def _get_rate(conn: Connection) -> Decimal:
    row = conn.execute(
        """
        SELECT rate_to_rub
        FROM exchange_rates
        WHERE currency = 'CNY'
        ORDER BY fetched_at DESC
        LIMIT 1
        """
    ).fetchone()
    return Decimal(row["rate_to_rub"]) if row else Decimal("12.50")


def _require_admin(conn: Connection, user_id: int) -> None:
    row = conn.execute(
        "SELECT rights FROM users WHERE user_id = %s LIMIT 1",
        (user_id,),
    ).fetchone()
    if not row or row.get("rights") != "admin":
        raise CoreError("forbidden", "Требуются права администратора", 403)


def create_withdrawal_request(
    conn: Connection,
    *,
    user_id: int,
    coins_amount: Decimal,
    wallet_type: str,
    wallet_address: str,
    idempotency_key: str,
) -> dict[str, Any]:
    _ensure_stub_mode()
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)
    if wallet_type not in WALLET_TYPES:
        raise CoreError("invalid_wallet_type", "Неподдерживаемый способ вывода", 400)
    if coins_amount < MIN_WITHDRAWAL_COINS:
        raise CoreError(
            "min_withdrawal_amount",
            f"Минимальная сумма вывода: {MIN_WITHDRAWAL_COINS} коинов",
            400,
        )
    clean_address = _validate_wallet_address(wallet_type, wallet_address)

    scoped_key = hashlib.sha256(
        f"withdrawal.create:{user_id}:{idempotency_key}".encode("utf-8")
    ).hexdigest()
    request_hash = hashlib.sha256(
        json.dumps(
            {
                "user_id": user_id,
                "coins_amount": str(coins_amount),
                "wallet_type": wallet_type,
                "wallet_address": clean_address,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (user_id,))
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
                    event_category="withdrawal",
                    event_name="withdrawal.rejected",
                    status="rejected",
                    actor_user_id=user_id,
                    subject_user_id=user_id,
                    amount_coins=coins_amount,
                    entity_type="withdrawal",
                    idempotency_key=scoped_key[:64],
                    metadata={"reason": "idempotency_conflict", "wallet_type": wallet_type},
                    independent=True,
                )
                raise CoreError("idempotency_conflict", "Idempotency-Key already used with different payload", 409)
            cached = dict(existing_idem["response_body"])
            cached["idempotent_replay"] = True
            record_activity_event(
                conn,
                event_category="withdrawal",
                event_name="withdrawal.replay",
                status="replay",
                actor_user_id=user_id,
                subject_user_id=user_id,
                amount_coins=coins_amount,
                amount_rub=cached.get("rub_amount"),
                entity_type="withdrawal",
                entity_id=str(cached["id"]) if cached.get("id") is not None else None,
                idempotency_key=scoped_key[:64],
                metadata={"wallet_type": wallet_type},
                independent=True,
            )
            return cached

        conn.execute(
            "INSERT INTO coins_wallet (user_id, coins_balance) VALUES (%s, 0) ON CONFLICT (user_id) DO NOTHING",
            (user_id,),
        )
        wallet = conn.execute(
            "SELECT coins_balance FROM coins_wallet WHERE user_id = %s FOR UPDATE",
            (user_id,),
        ).fetchone()
        balance = Decimal(wallet["coins_balance"]) if wallet else Decimal("0")
        if balance < coins_amount:
            record_activity_event(
                conn,
                event_category="withdrawal",
                event_name="withdrawal.rejected",
                status="rejected",
                actor_user_id=user_id,
                subject_user_id=user_id,
                amount_coins=coins_amount,
                balance_before=balance,
                balance_after=balance,
                entity_type="withdrawal",
                idempotency_key=scoped_key[:64],
                metadata={"reason": "insufficient_balance", "wallet_type": wallet_type},
                independent=True,
            )
            raise CoreError("insufficient_balance", "Недостаточно коинов на балансе", 409)

        rate = _get_rate(conn)
        rub_amount = (coins_amount * rate).quantize(Decimal("0.01"))

        updated_wallet = conn.execute(
            """
            UPDATE coins_wallet
            SET coins_balance = coins_balance - %s,
                updated_at = NOW()
            WHERE user_id = %s
            RETURNING coins_balance
            """,
            (coins_amount, user_id),
        ).fetchone()
        new_balance = Decimal(updated_wallet["coins_balance"])

        conn.execute(
            """
            INSERT INTO coin_transactions (
                user_id, type, coins_amount, rub_amount, yuan_rate,
                payment_method, payment_id, status, description
            )
            VALUES (%s, 'withdrawal', %s, %s, %s, 'stub', %s, 'pending', %s)
            """,
            (
                user_id,
                -coins_amount,
                rub_amount,
                rate,
                f"wd:{user_id}:{scoped_key[:24]}",
                f"Заявка на вывод ({wallet_type}): {coins_amount} коинов",
            ),
        )

        req_row = conn.execute(
            """
            INSERT INTO withdrawal_requests (
                user_id, coins_amount, rub_amount, yuan_rate,
                wallet_address, wallet_type, status
            )
            VALUES (%s, %s, %s, %s, %s, %s, 'pending')
            RETURNING id, created_at
            """,
            (user_id, coins_amount, rub_amount, rate, clean_address, wallet_type),
        ).fetchone()
        req_id = int(req_row["id"])

        conn.execute(
            """
            INSERT INTO core_outbox (event_type, aggregate_type, aggregate_id, payload)
            VALUES ('withdrawal.requested', 'withdrawal', %s, %s::jsonb)
            """,
            (
                str(req_id),
                json.dumps(
                    {
                        "request_id": req_id,
                        "user_id": user_id,
                        "coins_amount": float(coins_amount),
                        "rub_amount": float(rub_amount),
                        "wallet_type": wallet_type,
                        "wallet_address": clean_address,
                    }
                ),
            ),
        )

        response = {
            "id": req_id,
            "user_id": user_id,
            "coins_amount": float(coins_amount),
            "rub_amount": float(rub_amount),
            "yuan_rate": float(rate),
            "wallet_type": wallet_type,
            "wallet_address": clean_address,
            "status": "pending",
            "coins_balance": float(new_balance),
            "created_at": req_row["created_at"].isoformat() if req_row.get("created_at") else None,
            "idempotent_replay": False,
        }
        conn.execute(
            """
            INSERT INTO core_idempotency (idempotency_key, operation, request_hash, status_code, response_body)
            VALUES (%s, 'withdrawal.create', %s, 200, %s::jsonb)
            """,
            (scoped_key, request_hash, json.dumps(response)),
        )
        record_activity_event(
            conn,
            event_category="withdrawal",
            event_name="withdrawal.requested",
            status="pending",
            actor_user_id=user_id,
            subject_user_id=user_id,
            amount_coins=coins_amount,
            amount_rub=rub_amount,
            balance_before=balance,
            balance_after=new_balance,
            entity_type="withdrawal",
            entity_id=str(req_id),
            idempotency_key=scoped_key[:64],
            metadata={"wallet_type": wallet_type},
            independent=False,
        )
        return response


def list_user_withdrawals(conn: Connection, user_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, user_id, coins_amount, rub_amount, yuan_rate,
               wallet_address, wallet_type, status, admin_comment,
               created_at, processed_at
        FROM withdrawal_requests
        WHERE user_id = %s
        ORDER BY id DESC
        LIMIT 50
        """,
        (user_id,),
    ).fetchall()
    return [
        {
            "id": int(r["id"]),
            "user_id": int(r["user_id"]),
            "coins_amount": float(r["coins_amount"]),
            "rub_amount": float(r["rub_amount"]),
            "yuan_rate": float(r["yuan_rate"]),
            "wallet_address": r["wallet_address"],
            "wallet_type": r["wallet_type"],
            "status": r["status"],
            "admin_comment": r["admin_comment"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "processed_at": r["processed_at"].isoformat() if r["processed_at"] else None,
        }
        for r in rows
    ]


def list_admin_withdrawals(
    conn: Connection, actor_user_id: int, status_filter: str | None = None
) -> list[dict[str, Any]]:
    _require_admin(conn, actor_user_id)
    if status_filter:
        rows = conn.execute(
            """
            SELECT id, user_id, coins_amount, rub_amount, yuan_rate,
                   wallet_address, wallet_type, status, admin_comment,
                   created_at, processed_at
            FROM withdrawal_requests
            WHERE status = %s
            ORDER BY id DESC
            LIMIT 100
            """,
            (status_filter,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT id, user_id, coins_amount, rub_amount, yuan_rate,
                   wallet_address, wallet_type, status, admin_comment,
                   created_at, processed_at
            FROM withdrawal_requests
            ORDER BY id DESC
            LIMIT 100
            """
        ).fetchall()
    return [
        {
            "id": int(r["id"]),
            "user_id": int(r["user_id"]),
            "coins_amount": float(r["coins_amount"]),
            "rub_amount": float(r["rub_amount"]),
            "yuan_rate": float(r["yuan_rate"]),
            "wallet_address": r["wallet_address"],
            "wallet_type": r["wallet_type"],
            "status": r["status"],
            "admin_comment": r["admin_comment"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "processed_at": r["processed_at"].isoformat() if r["processed_at"] else None,
        }
        for r in rows
    ]


def resolve_withdrawal_request(
    conn: Connection,
    *,
    actor_user_id: int,
    request_id: int,
    decision: str,
    comment: str | None = None,
) -> dict[str, Any]:
    _ensure_stub_mode()
    if decision not in {"approve", "reject"}:
        raise CoreError("invalid_decision", "decision must be approve or reject", 400)

    target_status = "completed" if decision == "approve" else "rejected"
    with conn.transaction():
        _require_admin(conn, actor_user_id)
        req = conn.execute(
            """
            SELECT id, user_id, coins_amount, rub_amount, yuan_rate, status
            FROM withdrawal_requests
            WHERE id = %s
            FOR UPDATE
            """,
            (request_id,),
        ).fetchone()
        if req is None:
            raise CoreError("withdrawal_not_found", "Заявка на вывод не найдена", 404)

        if req["status"] == target_status:
            return {
                "id": int(req["id"]),
                "status": req["status"],
                "idempotent_replay": True,
            }
        if req["status"] != "pending":
            record_activity_event(
                conn,
                event_category="withdrawal",
                event_name="withdrawal.rejected",
                status="rejected",
                actor_user_id=actor_user_id,
                subject_user_id=int(req["user_id"]),
                amount_coins=req["coins_amount"],
                amount_rub=req["rub_amount"],
                entity_type="withdrawal",
                entity_id=str(request_id),
                metadata={
                    "reason": "invalid_withdrawal_transition",
                    "current_status": req["status"],
                    "decision": decision,
                },
                independent=True,
            )
            raise CoreError(
                "invalid_withdrawal_transition",
                f"Заявка уже обработана со статусом {req['status']}",
                409,
            )

        conn.execute(
            """
            UPDATE withdrawal_requests
            SET status = %s,
                admin_comment = %s,
                processed_at = NOW()
            WHERE id = %s
            """,
            (target_status, comment, request_id),
        )
        conn.execute(
            """
            UPDATE coin_transactions
            SET status = %s,
                completed_at = NOW()
            WHERE id = (
                SELECT id
                FROM coin_transactions
                WHERE user_id = %s
                  AND type = 'withdrawal'
                  AND status = 'pending'
                  AND coins_amount = %s
                ORDER BY id DESC
                LIMIT 1
            )
            """,
            (target_status, int(req["user_id"]), -Decimal(req["coins_amount"])),
        )

        if decision == "reject":
            uid = int(req["user_id"])
            amt = Decimal(req["coins_amount"])
            wallet_before = conn.execute(
                "SELECT coins_balance FROM coins_wallet WHERE user_id = %s FOR UPDATE",
                (uid,),
            ).fetchone()
            balance_before = Decimal(wallet_before["coins_balance"]) if wallet_before else Decimal("0")
            updated_wallet = conn.execute(
                """
                UPDATE coins_wallet
                SET coins_balance = coins_balance + %s,
                    updated_at = NOW()
                WHERE user_id = %s
                RETURNING coins_balance
                """,
                (amt, uid),
            ).fetchone()
            balance_after = Decimal(updated_wallet["coins_balance"]) if updated_wallet else balance_before + amt
            conn.execute(
                """
                INSERT INTO coin_transactions (
                    user_id, type, coins_amount, rub_amount, yuan_rate,
                    payment_method, payment_id, status, description, completed_at
                )
                VALUES (%s, 'withdrawal_refund', %s, %s, %s, 'stub', %s, 'completed', %s, NOW())
                """,
                (
                    uid,
                    amt,
                    req["rub_amount"],
                    req["yuan_rate"],
                    f"wd:{request_id}:refund",
                    comment or f"Возврат по отклонённой заявке #{request_id}",
                ),
            )
            record_activity_event(
                conn,
                event_category="withdrawal",
                event_name="withdrawal.rejected_by_admin",
                status="ok",
                actor_user_id=actor_user_id,
                subject_user_id=uid,
                amount_coins=req["coins_amount"],
                amount_rub=req["rub_amount"],
                balance_before=balance_before,
                balance_after=balance_after,
                entity_type="withdrawal",
                entity_id=str(request_id),
                metadata={"comment": comment} if comment else None,
                independent=False,
            )
        else:
            record_activity_event(
                conn,
                event_category="withdrawal",
                event_name="withdrawal.approved",
                status="ok",
                actor_user_id=actor_user_id,
                subject_user_id=int(req["user_id"]),
                amount_coins=req["coins_amount"],
                amount_rub=req["rub_amount"],
                entity_type="withdrawal",
                entity_id=str(request_id),
                metadata={"comment": comment} if comment else None,
                independent=False,
            )

        return {
            "id": int(req["id"]),
            "status": target_status,
            "idempotent_replay": False,
        }
