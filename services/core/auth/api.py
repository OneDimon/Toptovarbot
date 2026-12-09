from datetime import datetime, timedelta, timezone
import hmac
import os
import secrets
import uuid

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response

from core.auth.schemas import (
    AuthUserSummary,
    BotLoginConfirmRequest,
    BotLoginConfirmResponse,
    BotLoginResponse,
    BotLoginStatusResponse,
    LogoutResponse,
    TelegramWebAppRequest,
    TelegramWebAppResponse,
)
from core.auth.security import (
    LOGIN_COOKIE_NAME,
    SessionUser,
    clear_auth_cookies,
    create_session,
    get_current_session,
    hash_token,
    require_csrf_and_origin,
    set_auth_cookies,
    verify_telegram_init_data,
)
from core.auth.service import require_service_token
from core.errors import CoreError
from core.users.operations import ensure_user_exists, get_user_profile

BOT_LOGIN_TTL_SECONDS = 300
BOT_USERNAME = os.getenv("BOT_USERNAME", "BotTovarks_bot")

public_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
internal_router = APIRouter(
    prefix="/internal/v1/auth",
    tags=["auth"],
    dependencies=[Depends(require_service_token)],
)


@public_router.post("/telegram-webapp", response_model=TelegramWebAppResponse)
def auth_telegram_webapp(
    payload: TelegramWebAppRequest,
    request: Request,
    response: Response,
) -> TelegramWebAppResponse:
    bot_token = os.getenv("BOT_TOKEN", "")
    tg_user = verify_telegram_init_data(payload.init_data, bot_token=bot_token)
    user_id = int(tg_user["id"])
    full_name = " ".join(
        part for part in [tg_user.get("first_name"), tg_user.get("last_name")] if part
    ).strip() or tg_user.get("username")

    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        ensure_user_exists(conn, user_id=user_id, name=full_name)
        profile = get_user_profile(conn, user_id)
        session_token, csrf_token = create_session(conn, user_id=user_id, role=profile.role)

    set_auth_cookies(response, session_token, csrf_token)
    summary = AuthUserSummary(
        user_id=profile.user_id,
        name=profile.name,
        city=profile.city,
        role=profile.role,
        rights=profile.rights,
        onboarding_required=profile.onboarding_required,
    )
    return TelegramWebAppResponse(user=summary, onboarding_required=profile.onboarding_required)


@public_router.post("/bot-login", response_model=BotLoginResponse)
def create_bot_login(request: Request, response: Response) -> BotLoginResponse:
    request_id = uuid.uuid4()
    code = secrets.token_urlsafe(16)
    browser_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=BOT_LOGIN_TTL_SECONDS)

    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO core_bot_login_requests (id, code, status, browser_token_hash, expires_at)
                VALUES (%s, %s, 'pending', %s, %s)
                """,
                (request_id, code, hash_token(browser_token), expires_at),
            )

    response.set_cookie(
        key=LOGIN_COOKIE_NAME,
        value=browser_token,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/",
        max_age=BOT_LOGIN_TTL_SECONDS,
    )
    return BotLoginResponse(
        request_id=str(request_id),
        deep_link=f"https://t.me/{BOT_USERNAME}?start=login_{code}",
        expires_in=BOT_LOGIN_TTL_SECONDS,
    )


def _load_bot_login_for_browser(
    conn,
    request_id: str,
    tt_login: str | None,
) -> dict:
    if not tt_login:
        raise CoreError(
            code="forbidden",
            message="Missing browser login cookie",
            status_code=403,
        )
    try:
        req_uuid = uuid.UUID(request_id)
    except ValueError as exc:
        raise CoreError(code="not_found", message="Login request not found", status_code=404) from exc

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, status, user_id, browser_token_hash, expires_at, used_at
            FROM core_bot_login_requests
            WHERE id = %s
            """,
            (req_uuid,),
        )
        row = cur.fetchone()
    if not row:
        raise CoreError(code="not_found", message="Login request not found", status_code=404)
    if not hmac.compare_digest(row["browser_token_hash"], hash_token(tt_login)):
        raise CoreError(
            code="forbidden",
            message="Login request does not belong to this browser",
            status_code=403,
        )
    return row


@public_router.get("/bot-login/{request_id}", response_model=BotLoginStatusResponse)
def poll_bot_login(
    request_id: str,
    request: Request,
    response: Response,
    tt_login: str | None = Cookie(default=None, alias=LOGIN_COOKIE_NAME),
) -> BotLoginStatusResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        row = _load_bot_login_for_browser(conn, request_id, tt_login)
        status = row["status"]
        expires_at = row["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if status == "pending" and expires_at <= datetime.now(timezone.utc):
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE core_bot_login_requests SET status = 'expired' WHERE id = %s AND status = 'pending'",
                    (row["id"],),
                )
            return BotLoginStatusResponse(status="expired")

        if status == "confirmed" and row["used_at"] is None and row["user_id"] is not None:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE core_bot_login_requests
                    SET used_at = NOW()
                    WHERE id = %s AND status = 'confirmed' AND used_at IS NULL
                    RETURNING user_id
                    """,
                    (row["id"],),
                )
                claimed = cur.fetchone()
            if not claimed:
                return BotLoginStatusResponse(status="confirmed")
            user_id = int(claimed["user_id"])
            ensure_user_exists(conn, user_id=user_id)
            profile = get_user_profile(conn, user_id)
            session_token, csrf_token = create_session(conn, user_id=user_id, role=profile.role)
            set_auth_cookies(response, session_token, csrf_token)
            return BotLoginStatusResponse(status="confirmed")

        return BotLoginStatusResponse(status=status)


@public_router.post("/bot-login/{request_id}/cancel", response_model=BotLoginStatusResponse)
def cancel_bot_login(
    request_id: str,
    request: Request,
    tt_login: str | None = Cookie(default=None, alias=LOGIN_COOKIE_NAME),
) -> BotLoginStatusResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        row = _load_bot_login_for_browser(conn, request_id, tt_login)
        if row["status"] == "pending":
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE core_bot_login_requests SET status = 'cancelled' WHERE id = %s AND status = 'pending'",
                    (row["id"],),
                )
            return BotLoginStatusResponse(status="cancelled")
        return BotLoginStatusResponse(status=row["status"])


@internal_router.post("/bot-login/confirm", response_model=BotLoginConfirmResponse)
def confirm_bot_login(
    payload: BotLoginConfirmRequest,
    request: Request,
    x_tt_acting_user: int = Header(alias="X-TT-Acting-User"),
) -> BotLoginConfirmResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, status, expires_at
                FROM core_bot_login_requests
                WHERE code = %s
                """,
                (payload.code.strip(),),
            )
            row = cur.fetchone()
        if not row:
            raise CoreError(code="not_found", message="Login code not found", status_code=404)
        expires_at = row["expires_at"]
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if row["status"] != "pending":
            raise CoreError(
                code="invalid_state",
                message=f"Login request is already {row['status']}",
                status_code=409,
            )
        if expires_at <= datetime.now(timezone.utc):
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE core_bot_login_requests SET status = 'expired' WHERE id = %s",
                    (row["id"],),
                )
            raise CoreError(
                code="login_request_expired",
                message="Login request has expired",
                status_code=410,
            )
        ensure_user_exists(conn, user_id=x_tt_acting_user)
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE core_bot_login_requests
                SET status = 'confirmed', user_id = %s
                WHERE id = %s
                """,
                (x_tt_acting_user, row["id"]),
            )
        return BotLoginConfirmResponse(status="confirmed", request_id=str(row["id"]))


@public_router.post(
    "/logout",
    response_model=LogoutResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def logout(
    request: Request,
    response: Response,
    session: SessionUser = Depends(get_current_session),
) -> LogoutResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE core_sessions SET revoked_at = NOW() WHERE id = %s",
                (uuid.UUID(session.session_id),),
            )
    clear_auth_cookies(response)
    return LogoutResponse(status="ok")
