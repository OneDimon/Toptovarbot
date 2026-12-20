from decimal import Decimal
import os
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import BaseModel, Field

from core.activity_log import record_activity_event
from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.errors import CoreError
from core.payments.stub import StubPaymentService
from core.payments.withdrawals import (
    create_withdrawal_request,
    list_admin_withdrawals,
    list_user_withdrawals,
    resolve_withdrawal_request,
)

internal_router = APIRouter(
    prefix="/internal/v1/payments",
    tags=["payments"],
    dependencies=[Depends(require_service_token)],
)
public_router = APIRouter(prefix="/api/v1/wallet", tags=["wallet"])

_stub = StubPaymentService()

WALLET_HELP_TEXT = (
    "1 коин равен 1 юаню (CNY) по курсу ЦБ РФ. "
    "На тестовом стенде пополнение работает только через заглушку без реального списания."
)


def _is_stub_mode() -> bool:
    return os.getenv("CORE_PAYMENT_MODE", "stub").strip().lower() == "stub"


def _get_coin_rate(conn) -> tuple[Decimal, str, str | None]:
    row = conn.execute(
        """
        SELECT rate_to_rub, source, fetched_at
        FROM exchange_rates
        WHERE currency = 'CNY'
        ORDER BY fetched_at DESC
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        return Decimal("12.50"), "stub_default", None
    fetched_at = row["fetched_at"].isoformat() if row.get("fetched_at") else None
    return Decimal(row["rate_to_rub"]), str(row.get("source") or "cbr.ru"), fetched_at


class StubPaymentEventRequest(BaseModel):
    user_id: int
    payment_method: str = "stub"
    payment_id: str
    amount: Decimal
    status: str = "completed"
    description: str | None = None


class StubTopupCreateRequest(BaseModel):
    amount: Decimal = Field(gt=0, le=100000)
    description: str | None = Field(default=None, max_length=300)


class StubSimulateRequest(BaseModel):
    status: Literal["completed", "failed", "cancelled", "refunded"]


class WithdrawalCreateRequest(BaseModel):
    coins_amount: Decimal = Field(gt=0, le=100000)
    wallet_type: Literal["usdt_trc20", "usdt_erc20", "btc", "bank_card"]
    wallet_address: str = Field(min_length=1, max_length=200)


class WithdrawalResolveRequest(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str | None = Field(default=None, max_length=500)


@internal_router.post("/stub/event")
def internal_stub_payment_event(payload: StubPaymentEventRequest, request: Request) -> dict:
    with request.app.state.db_pool.connection() as conn:
        return _stub.handle_event(
            conn,
            user_id=payload.user_id,
            payment_method=payload.payment_method,
            payment_id=payload.payment_id,
            amount=payload.amount,
            status=payload.status,
            description=payload.description,
        )


@public_router.get("")
def public_get_wallet(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> dict:
    with request.app.state.db_pool.connection() as conn:
        wallet = conn.execute(
            "SELECT coins_balance FROM coins_wallet WHERE user_id = %s",
            (session.user_id,),
        ).fetchone()
        balance = Decimal(wallet["coins_balance"]) if wallet else Decimal("0")
        rate, source, fetched_at = _get_coin_rate(conn)
        rub_equivalent = (balance * rate).quantize(Decimal("0.01"))
        mode = os.getenv("CORE_PAYMENT_MODE", "stub").strip().lower()
        return {
            "user_id": session.user_id,
            "coins_balance": float(balance),
            "coin_rate_rub": float(rate),
            "rub_equivalent": float(rub_equivalent),
            "rate_currency": "CNY",
            "rate_source": source,
            "rate_fetched_at": fetched_at,
            "payment_mode": mode,
            "stub_enabled": mode == "stub",
            "help_text": WALLET_HELP_TEXT,
        }


@public_router.get("/transactions")
def public_list_wallet_transactions(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: SessionUser = Depends(get_current_session),
) -> dict:
    with request.app.state.db_pool.connection() as conn:
        total_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM coin_transactions WHERE user_id = %s",
            (session.user_id,),
        ).fetchone()
        rows = conn.execute(
            """
            SELECT
                id, type, coins_amount, rub_amount, yuan_rate,
                payment_method, payment_id, status, description,
                created_at, completed_at
            FROM coin_transactions
            WHERE user_id = %s
            ORDER BY id DESC
            LIMIT %s OFFSET %s
            """,
            (session.user_id, limit, offset),
        ).fetchall()
        items = [
            {
                "id": int(r["id"]),
                "type": r["type"],
                "coins_amount": float(r["coins_amount"]),
                "rub_amount": float(r["rub_amount"]) if r["rub_amount"] is not None else None,
                "yuan_rate": float(r["yuan_rate"]) if r["yuan_rate"] is not None else None,
                "payment_method": r["payment_method"],
                "payment_id": r["payment_id"],
                "status": r["status"],
                "description": r["description"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "completed_at": r["completed_at"].isoformat() if r["completed_at"] else None,
            }
            for r in rows
        ]
        return {"total": int(total_row["cnt"] if total_row else 0), "items": items}


@public_router.post("/topup/stub", dependencies=[Depends(require_csrf_and_origin)])
def public_create_stub_topup(
    payload: StubTopupCreateRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> dict:
    if not _is_stub_mode():
        raise CoreError("payment_stub_disabled", "Тестовое пополнение отключено", 403)
    payment_id = f"stub-{uuid.uuid4().hex[:16]}"
    with request.app.state.db_pool.connection() as conn:
        rate, _, _ = _get_coin_rate(conn)
        rub_amount = (payload.amount * rate).quantize(Decimal("0.01"))
        res = _stub.handle_event(
            conn,
            user_id=session.user_id,
            payment_method="stub",
            payment_id=payment_id,
            amount=payload.amount,
            status="pending",
            description=payload.description or "Тестовое пополнение",
            rub_amount=rub_amount,
            yuan_rate=rate,
        )
    return {
        "transaction_id": res["transaction_id"],
        "payment_id": payment_id,
        "amount": float(payload.amount),
        "rub_amount": float(rub_amount),
        "yuan_rate": float(rate),
        "status": res["status"],
        "coins_balance": float(Decimal(res["coins_balance"])),
    }


@public_router.post("/topup/stub/{payment_id}/simulate", dependencies=[Depends(require_csrf_and_origin)])
def public_simulate_stub_topup(
    payment_id: str,
    payload: StubSimulateRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> dict:
    if not _is_stub_mode():
        raise CoreError("payment_stub_disabled", "Тестовое пополнение отключено", 403)
    with request.app.state.db_pool.connection() as conn:
        tx = conn.execute(
            """
            SELECT id, user_id, coins_amount
            FROM coin_transactions
            WHERE payment_method = 'stub' AND payment_id = %s
            LIMIT 1
            """,
            (payment_id,),
        ).fetchone()
        if tx is None:
            record_activity_event(
                conn,
                event_category="topup",
                event_name="topup.rejected",
                status="rejected",
                actor_user_id=session.user_id,
                entity_type="topup",
                entity_id=payment_id,
                metadata={
                    "reason": "payment_not_found",
                    "payment_id": payment_id,
                    "target_status": payload.status,
                },
                independent=True,
            )
            raise CoreError("payment_not_found", "Платёж не найден", 404)
        if int(tx["user_id"]) != session.user_id:
            record_activity_event(
                conn,
                event_category="topup",
                event_name="topup.rejected",
                status="rejected",
                actor_user_id=session.user_id,
                subject_user_id=int(tx["user_id"]),
                amount_coins=tx["coins_amount"],
                entity_type="topup",
                entity_id=payment_id,
                metadata={
                    "reason": "forbidden",
                    "payment_id": payment_id,
                    "transaction_id": tx["id"],
                    "target_status": payload.status,
                },
                independent=True,
            )
            raise CoreError("forbidden", "Чужой платёж", 403)
        res = _stub.handle_event(
            conn,
            user_id=session.user_id,
            payment_method="stub",
            payment_id=payment_id,
            amount=Decimal(tx["coins_amount"]),
            status=payload.status,
        )
    return {
        "transaction_id": res["transaction_id"],
        "payment_id": payment_id,
        "status": res["status"],
        "coins_balance": float(Decimal(res["coins_balance"])),
        "idempotent_replay": res["idempotent_replay"],
    }


@public_router.post("/withdrawals", dependencies=[Depends(require_csrf_and_origin)])
def public_create_withdrawal(
    payload: WithdrawalCreateRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> dict:
    with request.app.state.db_pool.connection() as conn:
        return create_withdrawal_request(
            conn,
            user_id=session.user_id,
            coins_amount=payload.coins_amount,
            wallet_type=payload.wallet_type,
            wallet_address=payload.wallet_address,
            idempotency_key=idempotency_key,
        )


@public_router.get("/withdrawals")
def public_list_my_withdrawals(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> list[dict]:
    with request.app.state.db_pool.connection() as conn:
        return list_user_withdrawals(conn, session.user_id)


@public_router.get("/withdrawals/admin")
def public_list_admin_withdrawals(
    request: Request,
    status: str | None = Query(default=None),
    session: SessionUser = Depends(get_current_session),
) -> list[dict]:
    with request.app.state.db_pool.connection() as conn:
        return list_admin_withdrawals(conn, session.user_id, status_filter=status)


@public_router.post("/withdrawals/{request_id}/resolve", dependencies=[Depends(require_csrf_and_origin)])
def public_resolve_withdrawal(
    request_id: int,
    payload: WithdrawalResolveRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> dict:
    with request.app.state.db_pool.connection() as conn:
        return resolve_withdrawal_request(
            conn,
            actor_user_id=session.user_id,
            request_id=request_id,
            decision=payload.decision,
            comment=payload.comment,
        )
