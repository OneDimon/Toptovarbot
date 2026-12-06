from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import os
import uuid

import psycopg
from psycopg.rows import dict_row
import pytest

from core.errors import CoreError
from core.migrate import apply_migrations
from core.payments.stub import StubPaymentService


def _test_dsn() -> str:
    return os.getenv(
        "CORE_TEST_DATABASE_URL",
        os.getenv("CORE_DATABASE_URL", "postgresql://postgres@127.0.0.1:5432/toptovar_test"),
    )


@pytest.fixture(scope="module", autouse=True)
def ensure_schema() -> None:
    dsn = _test_dsn()
    apply_migrations(dsn)


@pytest.fixture()
def stub_user(monkeypatch):
    monkeypatch.setenv("CORE_PAYMENT_MODE", "stub")
    dsn = _test_dsn()
    uid = 995001
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM coin_transactions WHERE user_id = %s", (uid,))
            cur.execute("DELETE FROM coins_wallet WHERE user_id = %s", (uid,))
            cur.execute(
                "INSERT INTO users (user_id, name) VALUES (%s, 'stub_user') ON CONFLICT (user_id) DO NOTHING",
                (uid,),
            )
        conn.commit()
    return dsn, uid


def test_stub_payment_completed_failed_cancelled(stub_user):
    dsn, uid = stub_user
    svc = StubPaymentService()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        res_fail = svc.handle_event(
            conn,
            user_id=uid,
            payment_method="stub",
            payment_id=f"fail-{uuid.uuid4().hex}",
            amount=Decimal("40"),
            status="failed",
        )
        assert Decimal(res_fail["coins_balance"]) == Decimal("0")

        res_cancel = svc.handle_event(
            conn,
            user_id=uid,
            payment_method="stub",
            payment_id=f"cancel-{uuid.uuid4().hex}",
            amount=Decimal("40"),
            status="cancelled",
        )
        assert Decimal(res_cancel["coins_balance"]) == Decimal("0")

        res_ok = svc.handle_event(
            conn,
            user_id=uid,
            payment_method="stub",
            payment_id=f"ok-{uuid.uuid4().hex}",
            amount=Decimal("40"),
            status="completed",
        )
        assert Decimal(res_ok["coins_balance"]) == Decimal("40")


def test_stub_payment_concurrent_replay_single_credit(stub_user):
    dsn, uid = stub_user
    svc = StubPaymentService()
    pid = f"race-{uuid.uuid4().hex}"

    def worker():
        with psycopg.connect(dsn, row_factory=dict_row) as conn:
            return svc.handle_event(
                conn,
                user_id=uid,
                payment_method="stub",
                payment_id=pid,
                amount=Decimal("40"),
                status="completed",
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1, r2 = [f.result() for f in (pool.submit(worker), pool.submit(worker))]

    assert Decimal(r1["coins_balance"]) == Decimal("40")
    assert Decimal(r2["coins_balance"]) == Decimal("40")
    assert {r1["idempotent_replay"], r2["idempotent_replay"]} == {False, True}


def test_stub_payment_rollback_on_error(stub_user):
    dsn, uid = stub_user
    svc = StubPaymentService()
    pid = f"boom-{uuid.uuid4().hex}"

    def boom():
        raise RuntimeError("simulated failure")

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with pytest.raises(RuntimeError, match="simulated failure"):
            svc.handle_event(
                conn,
                user_id=uid,
                payment_method="stub",
                payment_id=pid,
                amount=Decimal("40"),
                status="completed",
                before_wallet_hook=boom,
            )

        row = conn.execute(
            "SELECT id FROM coin_transactions WHERE payment_method = 'stub' AND payment_id = %s",
            (pid,),
        ).fetchone()
        assert row is None


def test_stub_payment_disabled_mode(stub_user, monkeypatch):
    dsn, uid = stub_user
    monkeypatch.setenv("CORE_PAYMENT_MODE", "disabled")
    svc = StubPaymentService()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with pytest.raises(CoreError) as exc:
            svc.handle_event(
                conn,
                user_id=uid,
                payment_method="stub",
                payment_id=f"dis-{uuid.uuid4().hex}",
                amount=Decimal("10"),
                status="completed",
            )
        assert exc.value.status_code == 403
