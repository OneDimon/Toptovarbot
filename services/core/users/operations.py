import hashlib
import json
from typing import Any, Callable, TypeVar

from fastapi.encoders import jsonable_encoder
from psycopg import Connection

from core.errors import CoreError
from core.users.schemas import (
    OnboardingRequest,
    SyncContactRequest,
    UpdateCityRequest,
    UpdateRoleRequest,
    UserProfileResponse,
    is_valid_city,
)

T = TypeVar("T")


def _request_hash(operation: str, payload: dict[str, Any]) -> str:
    raw = json.dumps({"op": operation, "payload": payload}, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def run_idempotent(
    conn: Connection,
    idempotency_key: str,
    operation: str,
    payload: dict[str, Any],
    fn: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    if not idempotency_key.strip():
        return fn()

    req_hash = _request_hash(operation, payload)
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT request_hash, response_body
            FROM core_idempotency
            WHERE idempotency_key = %s AND operation = %s
            """,
            (idempotency_key, operation),
        )
        existing = cur.fetchone()
    if existing:
        if existing["request_hash"] != req_hash:
            raise CoreError(
                code="idempotency_conflict",
                message="Idempotency-Key already used with different payload",
                status_code=409,
            )
        return dict(existing["response_body"])

    result = fn()
    encoded = jsonable_encoder(result)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO core_idempotency (idempotency_key, operation, request_hash, status_code, response_body)
            VALUES (%s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (idempotency_key) DO NOTHING
            """,
            (idempotency_key, operation, req_hash, 200, json.dumps(encoded)),
        )
    return encoded


def ensure_user_exists(conn: Connection, user_id: int, name: str | None = None) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO users (user_id, name, rights, offerta)
            VALUES (%s, %s, 'user', false)
            ON CONFLICT (user_id) DO NOTHING
            """,
            (user_id, name[:100] if name else None),
        )


def _resolve_sponsor_id(conn: Connection, sponsor_code: str | None) -> int | None:
    if not sponsor_code:
        return None
    code = sponsor_code.strip()
    if not code:
        return None
    if code.isdigit():
        candidate_id = int(code)
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM users WHERE user_id = %s", (candidate_id,))
            row = cur.fetchone()
            return int(row["user_id"]) if row else None
    with conn.cursor() as cur:
        cur.execute("SELECT user_id FROM referral WHERE link = %s LIMIT 1", (code,))
        row = cur.fetchone()
        return int(row["user_id"]) if row else None


def assign_first_sponsor(conn: Connection, user_id: int, sponsor_code: str | None) -> None:
    sponsor_id = _resolve_sponsor_id(conn, sponsor_code)
    if sponsor_id is None or sponsor_id == user_id:
        return
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO referral (user_id, link, referrer_id)
            VALUES (%s, %s, %s)
            ON CONFLICT (user_id) DO NOTHING
            """,
            (user_id, str(user_id), sponsor_id),
        )


def get_user_profile(conn: Connection, user_id: int) -> UserProfileResponse:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT u.user_id, u.name, u.city, u.active_role, u.rights, u.offerta,
                   u.tfone, u.subscription, u.date_end_subscription, u.organization,
                   r.referrer_id AS sponsor_id
            FROM users u
            LEFT JOIN referral r ON r.user_id = u.user_id
            WHERE u.user_id = %s
            """,
            (user_id,),
        )
        row = cur.fetchone()
    if not row:
        raise CoreError(code="not_found", message="User not found", status_code=404)

    offerta = bool(row["offerta"])
    tfone = row["tfone"]
    role = row["active_role"] or "buyer"
    onboarding_required = not (offerta and bool(tfone and str(tfone).strip()))
    return UserProfileResponse(
        user_id=int(row["user_id"]),
        name=row["name"],
        city=row["city"],
        role=role,
        rights=row["rights"] or "user",
        offerta=offerta,
        tfone=tfone,
        subscription=row["subscription"],
        date_end_subscription=row["date_end_subscription"],
        organization=row["organization"],
        sponsor_id=int(row["sponsor_id"]) if row["sponsor_id"] is not None else None,
        onboarding_required=onboarding_required,
    )


def _validate_city(city: str) -> str:
    value = city.strip()
    if not is_valid_city(value):
        raise CoreError(
            code="validation_error",
            message="Введите корректное название города",
            status_code=422,
        )
    return value


def apply_onboarding(
    conn: Connection,
    user_id: int,
    payload: OnboardingRequest,
    idempotency_key: str = "",
) -> UserProfileResponse:
    def _op() -> dict[str, Any]:
        ensure_user_exists(conn, user_id)
        city_val = _validate_city(payload.city) if payload.city is not None else None

        with conn.cursor() as cur:
            if payload.phone is not None:
                cur.execute("SELECT tfone FROM users WHERE user_id = %s FOR NO KEY UPDATE", (user_id,))
                phone = (cur.fetchone()["tfone"] or "").strip()
                if not phone or phone != payload.phone.strip():
                    raise CoreError(
                        code="contact_not_confirmed",
                        message="Поделитесь своим номером телефона через Telegram",
                        status_code=422,
                    )
            cur.execute(
                """
                UPDATE users
                SET offerta = CASE WHEN %s THEN TRUE ELSE offerta END,
                    city = COALESCE(%s, city),
                    active_role = COALESCE(%s, active_role)
                WHERE user_id = %s
                """,
                (payload.offerta, city_val, payload.role, user_id),
            )
        if payload.sponsor_code:
            assign_first_sponsor(conn, user_id, payload.sponsor_code)
        return get_user_profile(conn, user_id).model_dump()

    data = run_idempotent(
        conn,
        idempotency_key=idempotency_key,
        operation=f"me_onboarding:{user_id}",
        payload=payload.model_dump(),
        fn=_op,
    )
    return UserProfileResponse(**data)


def update_role(
    conn: Connection,
    user_id: int,
    payload: UpdateRoleRequest,
    idempotency_key: str = "",
) -> UserProfileResponse:
    def _op() -> dict[str, Any]:
        ensure_user_exists(conn, user_id)
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET active_role = %s WHERE user_id = %s",
                (payload.role, user_id),
            )
        return get_user_profile(conn, user_id).model_dump()

    data = run_idempotent(
        conn,
        idempotency_key=idempotency_key,
        operation=f"me_role:{user_id}",
        payload=payload.model_dump(),
        fn=_op,
    )
    return UserProfileResponse(**data)


def update_city(
    conn: Connection,
    user_id: int,
    payload: UpdateCityRequest,
    idempotency_key: str = "",
) -> UserProfileResponse:
    city_val = _validate_city(payload.city)

    def _op() -> dict[str, Any]:
        ensure_user_exists(conn, user_id)
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET city = %s WHERE user_id = %s",
                (city_val, user_id),
            )
        return get_user_profile(conn, user_id).model_dump()

    data = run_idempotent(
        conn,
        idempotency_key=idempotency_key,
        operation=f"me_city:{user_id}",
        payload={"city": city_val},
        fn=_op,
    )
    return UserProfileResponse(**data)


def sync_contact(
    conn: Connection,
    user_id: int,
    payload: SyncContactRequest,
) -> UserProfileResponse:
    ensure_user_exists(conn, user_id, name=payload.name)
    phone_val = payload.phone.strip()
    if not phone_val:
        raise CoreError(
            code="validation_error",
            message="Phone cannot be empty",
            status_code=422,
        )
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE users
            SET tfone = %s,
                name = COALESCE(%s, name),
                offerta = CASE WHEN %s IS TRUE THEN TRUE ELSE offerta END
            WHERE user_id = %s
            """,
            (phone_val, payload.name[:100] if payload.name else None, payload.offerta, user_id),
        )
    if payload.sponsor_code:
        assign_first_sponsor(conn, user_id, payload.sponsor_code)
    return get_user_profile(conn, user_id)
