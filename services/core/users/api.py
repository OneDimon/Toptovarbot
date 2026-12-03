from fastapi import APIRouter, Depends, Header, Request

from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.auth.service import require_service_token
from core.errors import CoreError
from core.users.operations import (
    apply_onboarding,
    get_user_profile,
    sync_contact,
    update_city,
    update_role,
)
from core.users.roles import get_role_settings, update_loader_settings
from core.users.schemas import (
    LoaderLocationUpdate,
    OnboardingRequest,
    RoleSettingsResponse,
    SyncContactRequest,
    UpdateCityRequest,
    UpdateRoleRequest,
    UserProfileResponse,
)

public_router = APIRouter(prefix="/api/v1", tags=["users"])
internal_router = APIRouter(
    prefix="/internal/v1/users",
    tags=["users"],
    dependencies=[Depends(require_service_token)],
)


@public_router.get("/me", response_model=UserProfileResponse)
def get_me(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> UserProfileResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return get_user_profile(conn, session.user_id)


@public_router.get("/me/roles", response_model=RoleSettingsResponse)
def get_my_role_settings(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> RoleSettingsResponse:
    with request.app.state.db_pool.connection() as conn:
        return get_role_settings(conn, session.user_id)


@public_router.put(
    "/me/roles/loader",
    response_model=RoleSettingsResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def put_my_loader_settings(
    payload: LoaderLocationUpdate,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> RoleSettingsResponse:
    with request.app.state.db_pool.connection() as conn:
        return update_loader_settings(conn, session.user_id, payload)


@public_router.post(
    "/me/onboarding",
    response_model=UserProfileResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def post_me_onboarding(
    payload: OnboardingRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> UserProfileResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return apply_onboarding(
            conn,
            user_id=session.user_id,
            payload=payload,
            idempotency_key=idempotency_key,
        )


@public_router.patch(
    "/me/role",
    response_model=UserProfileResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def patch_me_role(
    payload: UpdateRoleRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> UserProfileResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return update_role(
            conn,
            user_id=session.user_id,
            payload=payload,
            idempotency_key=idempotency_key,
        )


@public_router.patch(
    "/me/city",
    response_model=UserProfileResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def patch_me_city(
    payload: UpdateCityRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> UserProfileResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return update_city(
            conn,
            user_id=session.user_id,
            payload=payload,
            idempotency_key=idempotency_key,
        )


@public_router.get("/users/{user_id}", response_model=UserProfileResponse)
def get_user_by_id(
    user_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> UserProfileResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        if session.user_id != user_id:
            caller = get_user_profile(conn, session.user_id)
            if caller.rights != "admin":
                raise CoreError(
                    code="forbidden",
                    message="Access to another user's private profile is forbidden",
                    status_code=403,
                )
        return get_user_profile(conn, user_id)


@internal_router.post("/sync-contact", response_model=UserProfileResponse)
def internal_sync_contact(
    payload: SyncContactRequest,
    request: Request,
    x_tt_acting_user: int = Header(alias="X-TT-Acting-User"),
) -> UserProfileResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return sync_contact(conn, user_id=x_tt_acting_user, payload=payload)
