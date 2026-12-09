from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
from typing import Callable

from psycopg import Connection

from core.errors import CoreError
from core.users.roles import require_ready_role
from core.verification.schemas import (
    SubmitVerificationRequest,
    SubmitVerificationResponse,
    TakeVerificationResponse,
    VerificationRequestResponse,
    VerificationTaskDTO,
)


def _norm_contact(value: str | None) -> str:
    return "".join((value or "").strip().lower().split())


def _get_task_row(conn: Connection, task_id: int) -> dict | None:
    return conn.execute(
        """
        SELECT
            vt.id, vt.seller_id, u.name AS seller_name, u.organization,
            l.address, l.name_of_place, vt.verifier_id, vt.status,
            vt.contacts_matched, vt.bonus_paid, vt.bonus_amount,
            vt.created_at, vt.expires_at
        FROM verification_tasks vt
        LEFT JOIN users u ON u.user_id = vt.seller_id
        LEFT JOIN location l ON l.user_id = vt.seller_id
        WHERE vt.id = %s
        """,
        (task_id,),
    ).fetchone()


def request_verification(conn: Connection, *, seller_id: int) -> VerificationRequestResponse:
    with conn.transaction():
        require_ready_role(conn, seller_id, "seller")

        contacts = conn.execute(
            "SELECT contacts FROM contacts WHERE user_id = %s AND COALESCE(TRIM(contacts), '') <> ''",
            (seller_id,),
        ).fetchall()
        if len(contacts) < 2:
            raise CoreError(
                "insufficient_contacts",
                "Для QR-верификации нужны локация и минимум 2 контакта",
                400,
            )

        conn.execute(
            """
            UPDATE verification_tasks
            SET status = 'expired'
            WHERE seller_id = %s
              AND status IN ('pending', 'taken')
              AND expires_at <= CURRENT_TIMESTAMP
            """,
            (seller_id,),
        )
        existing = conn.execute(
            """
            SELECT vt.id, vt.status, vt.expires_at, l.qr_token
            FROM verification_tasks vt
            JOIN location l ON l.user_id = vt.seller_id
            WHERE vt.seller_id = %s AND vt.status IN ('pending', 'taken') AND vt.expires_at > NOW()
            ORDER BY vt.id DESC LIMIT 1
            """,
            (seller_id,),
        ).fetchone()
        if existing and existing["qr_token"]:
            token = existing["qr_token"]
            return VerificationRequestResponse(
                task_id=int(existing["id"]),
                qr_token=token,
                qr_link=f"/verify?token={token}",
                status=existing["status"],
                expires_at=existing["expires_at"],
            )

        qr_token = secrets.token_urlsafe(24)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=72)
        conn.execute(
            "UPDATE location SET qr_token = %s, qr_token_expires_at = %s WHERE user_id = %s",
            (qr_token, expires_at, seller_id),
        )
        row = conn.execute(
            """
            INSERT INTO verification_tasks (seller_id, status, expires_at, bonus_amount)
            VALUES (%s, 'pending', %s, 5)
            RETURNING id, status, expires_at
            """,
            (seller_id, expires_at),
        ).fetchone()
        return VerificationRequestResponse(
            task_id=int(row["id"]),
            qr_token=qr_token,
            qr_link=f"/verify?token={qr_token}",
            status=row["status"],
            expires_at=row["expires_at"],
        )


def get_my_verification(conn: Connection, *, seller_id: int) -> VerificationRequestResponse | None:
    row = conn.execute(
        """
        SELECT vt.id, vt.status, vt.expires_at, l.qr_token
        FROM verification_tasks vt
        LEFT JOIN location l ON l.user_id = vt.seller_id
        WHERE vt.seller_id = %s
        ORDER BY vt.id DESC LIMIT 1
        """,
        (seller_id,),
    ).fetchone()
    if row is None:
        return None
    token = row["qr_token"] or ""
    return VerificationRequestResponse(
        task_id=int(row["id"]),
        qr_token=token,
        qr_link=f"/verify?token={token}" if token else "",
        status=row["status"],
        expires_at=row["expires_at"],
    )


def list_pending_tasks(conn: Connection, *, verifier_id: int) -> list[VerificationTaskDTO]:
    require_ready_role(conn, verifier_id, "loader")
    rows = conn.execute(
        """
        SELECT
            vt.id, vt.seller_id, u.name AS seller_name, u.organization,
            l.address, l.name_of_place, vt.verifier_id, vt.status,
            vt.contacts_matched, vt.bonus_paid, vt.bonus_amount,
            vt.created_at, vt.expires_at
        FROM verification_tasks vt
        LEFT JOIN users u ON u.user_id = vt.seller_id
        LEFT JOIN location l ON l.user_id = vt.seller_id
        WHERE vt.status = 'pending' AND vt.expires_at > NOW() AND vt.seller_id <> %s
        ORDER BY vt.id DESC
        LIMIT 50
        """,
        (verifier_id,),
    ).fetchall()
    return [VerificationTaskDTO.model_validate(r) for r in rows]


def get_task_by_token(conn: Connection, *, verifier_id: int, token: str) -> VerificationTaskDTO:
    require_ready_role(conn, verifier_id, "loader")
    row = conn.execute(
        """
        SELECT vt.id
        FROM verification_tasks vt
        JOIN location l ON l.user_id = vt.seller_id
        WHERE l.qr_token = %s AND vt.status IN ('pending', 'taken') AND vt.expires_at > NOW()
        ORDER BY vt.id DESC LIMIT 1
        """,
        (token.strip(),),
    ).fetchone()
    if row is None:
        raise CoreError("verification_not_found", "QR-код не найден или просрочен", 404)
    return VerificationTaskDTO.model_validate(_get_task_row(conn, int(row["id"])))


def take_verification_task(
    conn: Connection,
    *,
    verifier_id: int,
    task_id: int,
    idempotency_key: str,
) -> TakeVerificationResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)

    scoped_key = hashlib.sha256(f"ver.take:{verifier_id}:{task_id}:{idempotency_key}".encode("utf-8")).hexdigest()
    request_hash = hashlib.sha256(f"{verifier_id}:{task_id}".encode("utf-8")).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        require_ready_role(conn, verifier_id, "loader")

        conn.execute(
            """
            UPDATE verification_tasks
            SET status = 'expired'
            WHERE seller_id = %s
              AND status IN ('pending', 'taken')
              AND expires_at <= CURRENT_TIMESTAMP
            """,
            (seller_id,),
        )
        existing = conn.execute(
            "SELECT request_hash, response_body FROM core_idempotency WHERE idempotency_key = %s FOR UPDATE",
            (scoped_key,),
        ).fetchone()
        if existing is not None:
            cached = dict(existing["response_body"])
            cached["idempotent_replay"] = True
            return TakeVerificationResponse.model_validate(cached)

        task = conn.execute(
            "SELECT id, seller_id, status FROM verification_tasks WHERE id = %s",
            (task_id,),
        ).fetchone()
        if task is None:
            raise CoreError("verification_not_found", "Задание не найдено", 404)
        if task["seller_id"] == verifier_id:
            raise CoreError("self_verification_forbidden", "Нельзя верифицировать собственный аккаунт", 403)

        updated = conn.execute(
            """
            UPDATE verification_tasks
            SET verifier_id = %s, status = 'taken', taken_at = NOW()
            WHERE id = %s AND status = 'pending' AND expires_at > NOW() AND seller_id <> %s
            RETURNING id
            """,
            (verifier_id, task_id, verifier_id),
        ).fetchone()
        if updated is None:
            raise CoreError("task_not_available", "Задание уже взято или просрочено", 409)

        dto = VerificationTaskDTO.model_validate(_get_task_row(conn, task_id))
        response = TakeVerificationResponse(task=dto, idempotent_replay=False)
        conn.execute(
            """
            INSERT INTO core_idempotency (idempotency_key, operation, request_hash, status_code, response_body)
            VALUES (%s, 'take_verification', %s, 200, %s::jsonb)
            """,
            (scoped_key, request_hash, json.dumps(response.model_dump(mode="json"), default=str)),
        )
        return response


def submit_verification_result(
    conn: Connection,
    *,
    verifier_id: int,
    task_id: int,
    payload: SubmitVerificationRequest,
    idempotency_key: str,
    before_bonus_hook: Callable[[], None] | None = None,
) -> SubmitVerificationResponse:
    if not idempotency_key or not idempotency_key.strip():
        raise CoreError("missing_idempotency_key", "Idempotency-Key header is required", 400)

    scoped_key = hashlib.sha256(f"ver.submit:{verifier_id}:{task_id}:{idempotency_key}".encode("utf-8")).hexdigest()
    request_hash = hashlib.sha256(payload.model_dump_json().encode("utf-8")).hexdigest()
    lock = int.from_bytes(bytes.fromhex(scoped_key[:16]), "big", signed=True)

    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s::bigint)", (lock,))
        require_ready_role(conn, verifier_id, "loader")

        conn.execute(
            """
            UPDATE verification_tasks
            SET status = 'expired'
            WHERE seller_id = %s
              AND status IN ('pending', 'taken')
              AND expires_at <= CURRENT_TIMESTAMP
            """,
            (seller_id,),
        )
        existing = conn.execute(
            "SELECT request_hash, response_body FROM core_idempotency WHERE idempotency_key = %s FOR UPDATE",
            (scoped_key,),
        ).fetchone()
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise CoreError("idempotency_conflict", "Idempotency-Key already used with different payload", 409)
            cached = dict(existing["response_body"])
            cached["idempotent_replay"] = True
            return SubmitVerificationResponse.model_validate(cached)

        task = conn.execute(
            "SELECT id, seller_id, verifier_id, status, bonus_amount FROM verification_tasks WHERE id = %s FOR UPDATE",
            (task_id,),
        ).fetchone()
        if task is None:
            raise CoreError("verification_not_found", "Задание не найдено", 404)
        if task["verifier_id"] != verifier_id:
            raise CoreError("forbidden", "Задание назначено другому проверяющему", 403)
        if task["status"] != "taken":
            raise CoreError("invalid_verification_state", "Задание уже завершено или недоступно", 409)

        seller_contacts = conn.execute(
            "SELECT contacts_type, contacts FROM contacts WHERE user_id = %s",
            (task["seller_id"],),
        ).fetchall()
        submitted_norm = {_norm_contact(v) for v in payload.submitted_contacts if _norm_contact(v)}

        matched = 0
        for c in seller_contacts:
            expected_norm = _norm_contact(c["contacts"])
            is_match = bool(expected_norm and expected_norm in submitted_norm)
            if is_match:
                matched += 1
            conn.execute(
                """
                INSERT INTO verification_contact_checks (task_id, contact_type, expected_value, submitted_value, is_match)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (task_id, c["contacts_type"], c["contacts"], ", ".join(payload.submitted_contacts), is_match),
            )

        bonus_awarded = 0
        if matched >= 2:
            bonus = int(task["bonus_amount"] or 5)
            conn.execute(
                """
                UPDATE verification_tasks
                SET status = 'confirmed', confirmed_at = NOW(), contacts_matched = %s,
                    location_photo = %s, bonus_paid = TRUE
                WHERE id = %s
                """,
                (matched, payload.location_photo, task_id),
            )
            conn.execute(
                "UPDATE location SET verified = TRUE, verified_at = NOW(), qr_token = NULL WHERE user_id = %s",
                (task["seller_id"],),
            )
            if before_bonus_hook is not None:
                before_bonus_hook()

            tx = conn.execute(
                """
                INSERT INTO coin_transactions (
                    user_id, type, coins_amount, payment_method, payment_id, status, description, completed_at
                )
                VALUES (%s, 'earn_verification', %s, 'verification', %s, 'completed', 'Бонус за QR-верификацию', NOW())
                ON CONFLICT (payment_method, payment_id) WHERE payment_method IS NOT NULL AND payment_id IS NOT NULL
                DO NOTHING
                RETURNING id
                """,
                (verifier_id, bonus, f"verify_task_{task_id}"),
            ).fetchone()
            if tx is not None:
                conn.execute(
                    """
                    INSERT INTO coins_wallet (user_id, coins_balance)
                    VALUES (%s, %s)
                    ON CONFLICT (user_id) DO UPDATE
                    SET coins_balance = coins_wallet.coins_balance + EXCLUDED.coins_balance,
                        updated_at = NOW()
                    """,
                    (verifier_id, bonus),
                )
                bonus_awarded = bonus
        else:
            conn.execute(
                """
                UPDATE verification_tasks
                SET status = 'rejected', confirmed_at = NOW(), contacts_matched = %s,
                    location_photo = %s, bonus_paid = FALSE
                WHERE id = %s
                """,
                (matched, payload.location_photo, task_id),
            )

        dto = VerificationTaskDTO.model_validate(_get_task_row(conn, task_id))
        response = SubmitVerificationResponse(task=dto, bonus_awarded=bonus_awarded, idempotent_replay=False)
        conn.execute(
            """
            INSERT INTO core_idempotency (idempotency_key, operation, request_hash, status_code, response_body)
            VALUES (%s, 'submit_verification', %s, 200, %s::jsonb)
            """,
            (scoped_key, request_hash, json.dumps(response.model_dump(mode="json"), default=str)),
        )
        return response


def expire_verification_tasks(conn: Connection, *, now: datetime | None = None) -> dict[str, int]:
    current = now or datetime.now(timezone.utc)
    with conn.transaction():
        exp_rows = conn.execute(
            """
            UPDATE verification_tasks
            SET status = 'expired'
            WHERE status = 'pending' AND expires_at <= %s
            RETURNING seller_id
            """,
            (current,),
        ).fetchall()
        for r in exp_rows:
            conn.execute("UPDATE location SET qr_token = NULL WHERE user_id = %s", (r["seller_id"],))

        rel_rows = conn.execute(
            """
            UPDATE verification_tasks
            SET status = 'pending', verifier_id = NULL, taken_at = NULL
            WHERE status = 'taken' AND taken_at <= %s - INTERVAL '24 hours' AND expires_at > %s
            RETURNING id
            """,
            (current, current),
        ).fetchall()
    return {"expired": len(exp_rows), "released": len(rel_rows)}
