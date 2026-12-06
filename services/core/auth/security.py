from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
import secrets
import time
from urllib.parse import parse_qsl
import uuid

from fastapi import Cookie, Header, Request, Response
from psycopg import Connection

from core.errors import CoreError

SESSION_COOKIE_NAME = "tt_session"
CSRF_COOKIE_NAME = "tt_csrf"
LOGIN_COOKIE_NAME = "tt_login"
SESSION_TTL_DAYS = 30
DEFAULT_ALLOWED_ORIGINS = {
    "http://localhost",
    "http://localhost:5173",
    "http://localhost:3000",
    "http://127.0.0.1",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000",
}
TEST_ALLOWED_ORIGINS = {
    "http://testserver",
    "https://testserver",
}


@dataclass(frozen=True)
class SessionUser:
    session_id: str
    user_id: int
    role: str


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_allowed_origins() -> set[str]:
    raw = os.getenv("CORE_ALLOWED_ORIGINS", "")
    if raw.strip():
        return {item.strip().rstrip("/") for item in raw.split(",") if item.strip()}
    if os.getenv("CORE_ENV", "").strip().lower() == "test":
        return DEFAULT_ALLOWED_ORIGINS | TEST_ALLOWED_ORIGINS
    return DEFAULT_ALLOWED_ORIGINS


def verify_telegram_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 86400,
    max_future_seconds: int = 60,
) -> dict:
    if not bot_token:
        raise CoreError(
            code="bot_token_unconfigured",
            message="BOT_TOKEN is not configured",
            status_code=503,
        )
    try:
        pairs = parse_qsl(init_data, strict_parsing=True)
    except ValueError as exc:
        raise CoreError(
            code="invalid_init_data",
            message="Malformed Telegram initData",
            status_code=401,
        ) from exc

    data = dict(pairs)
    provided_hash = data.pop("hash", None)
    if not provided_hash:
        raise CoreError(
            code="invalid_init_data",
            message="Missing hash in Telegram initData",
            status_code=401,
        )

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    computed_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(computed_hash, provided_hash):
        raise CoreError(
            code="invalid_init_data",
            message="Invalid Telegram initData signature",
            status_code=401,
        )

    try:
        auth_date = int(data.get("auth_date", "0"))
    except ValueError as exc:
        raise CoreError(
            code="invalid_init_data",
            message="Invalid auth_date in Telegram initData",
            status_code=401,
        ) from exc

    now_ts = int(time.time())
    if now_ts - auth_date > max_age_seconds:
        raise CoreError(
            code="init_data_expired",
            message="Telegram initData is expired",
            status_code=401,
        )
    if auth_date - now_ts > max_future_seconds:
        raise CoreError(
            code="invalid_init_data",
            message="Telegram initData auth_date is in the future",
            status_code=401,
        )

    raw_user = data.get("user")
    if not raw_user:
        raise CoreError(
            code="invalid_init_data",
            message="Missing user payload in Telegram initData",
            status_code=401,
        )
    try:
        user_payload = json.loads(raw_user)
    except json.JSONDecodeError as exc:
        raise CoreError(
            code="invalid_init_data",
            message="Malformed user JSON in Telegram initData",
            status_code=401,
        ) from exc

    if not isinstance(user_payload, dict) or not isinstance(user_payload.get("id"), int):
        raise CoreError(
            code="invalid_init_data",
            message="Missing numeric user.id in Telegram initData",
            status_code=401,
        )
    return user_payload


def create_session(conn: Connection, user_id: int, role: str) -> tuple[str, str]:
    session_id = uuid.uuid4()
    session_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO core_sessions (id, user_id, role, token_hash, expires_at)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (session_id, user_id, role, hash_token(session_token), expires_at),
        )
    return session_token, csrf_token


def set_auth_cookies(response: Response, session_token: str, csrf_token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
        max_age=SESSION_TTL_DAYS * 86400,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=True,
        samesite="lax",
        path="/",
        max_age=SESSION_TTL_DAYS * 86400,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/", samesite="lax")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/", samesite="lax")


def get_current_session(
    request: Request,
    tt_session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> SessionUser:
    if not tt_session:
        raise CoreError(
            code="unauthorized",
            message="Authentication required",
            status_code=401,
        )
    token_hash = hash_token(tt_session)
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, role, expires_at, revoked_at
                FROM core_sessions
                WHERE token_hash = %s
                """,
                (token_hash,),
            )
            row = cur.fetchone()
    if not row or row["revoked_at"] is not None:
        raise CoreError(
            code="unauthorized",
            message="Invalid or revoked session",
            status_code=401,
        )
    expires_at = row["expires_at"]
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise CoreError(
            code="session_expired",
            message="Session has expired",
            status_code=401,
        )
    return SessionUser(
        session_id=str(row["id"]),
        user_id=int(row["user_id"]),
        role=str(row["role"]),
    )


def require_csrf_and_origin(
    request: Request,
    tt_csrf: str | None = Cookie(default=None, alias=CSRF_COOKIE_NAME),
    x_tt_csrf: str | None = Header(default=None, alias="X-TT-CSRF"),
    origin: str | None = Header(default=None, alias="Origin"),
) -> None:
    if origin is not None:
        normalized_origin = origin.strip().rstrip("/")
        if normalized_origin not in get_allowed_origins():
            raise CoreError(
                code="forbidden",
                message="Invalid Origin header",
                status_code=403,
            )
    if not tt_csrf or not x_tt_csrf or not hmac.compare_digest(tt_csrf, x_tt_csrf):
        raise CoreError(
            code="csrf_failed",
            message="Missing or invalid CSRF token",
            status_code=403,
        )
