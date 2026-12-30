from typing import Literal

import os
from pathlib import Path
from uuid import UUID
from fastapi import APIRouter, Depends, Header, Query, Request, UploadFile
from fastapi.responses import FileResponse

from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.moderation.operations import (
    create_location_check,
    decide_location_check,
    grant_admin_rights,
    list_admin_audit,
    list_location_checks,
    require_admin,
    search_seller_for_check,
)
from core.moderation.schemas import (
    AdminAuditDTO,
    CreateLocationCheckRequest,
    GrantAdminRequest,
    GrantAdminResponse,
    LocationCheckDTO,
    LocationCheckDecisionRequest,
    LocationCheckResponse,
    SellerSearchItemDTO,
)
from core.seller.media import MAX_PHOTO_BYTES, store_media_bytes
from core.survey import dispatch_queue
from core.survey.dispatch import reschedule_queued
from core.survey.operations import get_now
from core.embeddings.settings import (
    VectorSearchSettings,
    get_vector_search_settings,
    save_vector_search_settings,
)
from core.survey.settings import SurveySettings, get_survey_settings, save_survey_settings
from core.users.roles import require_ready_role

public_router = APIRouter(prefix="/api/v1", tags=["moderation"])
internal_router = APIRouter(
    prefix="/internal/v1",
    tags=["moderation"],
    dependencies=[Depends(require_service_token)],
)


@public_router.get("/admin/survey-settings", response_model=SurveySettings)
def public_get_survey_settings(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SurveySettings:
    with request.app.state.db_pool.connection() as conn:
        require_admin(conn, session.user_id)
        return get_survey_settings(conn)


@public_router.put(
    "/admin/survey-settings",
    response_model=SurveySettings,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_put_survey_settings(
    payload: SurveySettings,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SurveySettings:
    moved = None
    with request.app.state.db_pool.connection() as conn:
        require_admin(conn, session.user_id)
        conn.execute("SELECT id FROM core_survey_settings WHERE id = 1 FOR UPDATE")
        previous = get_survey_settings(conn)
        settings = save_survey_settings(conn, payload)
        if (previous.start_time, previous.end_time) != (settings.start_time, settings.end_time):
            moved = reschedule_queued(conn, get_now(), settings)
    if moved is not None:
        scheduled_at, ids = moved
        dispatch_queue.enqueue_many(ids, scheduled_at)
    return settings


@public_router.get("/admin/vector-search-settings", response_model=VectorSearchSettings)
def public_get_vector_search_settings(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> VectorSearchSettings:
    with request.app.state.db_pool.connection() as conn:
        require_admin(conn, session.user_id)
        return get_vector_search_settings(conn)


@public_router.put(
    "/admin/vector-search-settings",
    response_model=VectorSearchSettings,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_put_vector_search_settings(
    payload: VectorSearchSettings,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> VectorSearchSettings:
    with request.app.state.db_pool.connection() as conn:
        require_admin(conn, session.user_id)
        conn.execute("SELECT id FROM core_vector_search_settings WHERE id = 1 FOR UPDATE")
        return save_vector_search_settings(conn, payload)


@public_router.get("/moderation/sellers/search", response_model=list[SellerSearchItemDTO])
def public_search_sellers(
    request: Request,
    q: str = Query(min_length=1, max_length=100),
    session: SessionUser = Depends(get_current_session),
) -> list[SellerSearchItemDTO]:
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "loader")
        return search_seller_for_check(conn, q)


@public_router.post(
    "/moderation/photos",
    status_code=201,
    dependencies=[Depends(require_csrf_and_origin)],
)
async def public_upload_moderation_photo(
    request: Request,
    file: UploadFile,
    session: SessionUser = Depends(get_current_session),
) -> dict[str, str]:
    raw = await file.read(MAX_PHOTO_BYTES + 1)
    with request.app.state.db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "loader")
        media = store_media_bytes(
            conn,
            owner_user_id=session.user_id,
            raw_bytes=raw,
            declared_content_type=file.content_type,
            namespace="moderation",
        )
    return {"photo_url": f"/api/v1/moderation/photos/{media['id']}"}


@public_router.get("/photos/{media_id}", response_class=FileResponse)
def public_get_moderation_photo(
    media_id: UUID,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> FileResponse:
    with request.app.state.db_pool.connection() as conn:
        media = conn.execute(
            "SELECT storage_key, content_type FROM core_media WHERE id = %s AND starts_with(storage_key, 'moderation/')",
            (media_id,),
        ).fetchone()
    if not media:
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    path = Path(os.getenv("CORE_MEDIA_DIR", "/tmp/toptovar_media")) / media["storage_key"]
    if not path.is_file():
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    return FileResponse(path, media_type=media["content_type"], headers={"Cache-Control": "private, no-store"})


@public_router.post(
    "/moderation/location-checks",
    status_code=201,
    response_model=LocationCheckResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_create_location_check(
    payload: CreateLocationCheckRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> LocationCheckResponse:
    with request.app.state.db_pool.connection() as conn:
        return create_location_check(
            conn, loader_id=session.user_id, payload=payload, idempotency_key=idempotency_key
        )


@public_router.get("/admin/location-checks", response_model=list[LocationCheckDTO])
def public_list_location_checks(
    request: Request,
    status: Literal["pending", "all"] = "pending",
    session: SessionUser = Depends(get_current_session),
) -> list[LocationCheckDTO]:
    with request.app.state.db_pool.connection() as conn:
        return list_location_checks(conn, admin_id=session.user_id, status_filter=status)


@public_router.post(
    "/admin/location-checks/{check_id}/decision",
    response_model=LocationCheckResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_decide_location_check(
    check_id: int,
    payload: LocationCheckDecisionRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> LocationCheckResponse:
    with request.app.state.db_pool.connection() as conn:
        return decide_location_check(
            conn,
            admin_id=session.user_id,
            check_id=check_id,
            approved=payload.approved,
            comment_admin=payload.comment_admin,
            idempotency_key=idempotency_key,
        )


@public_router.post(
    "/admin/rights/grant",
    response_model=GrantAdminResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_grant_admin(
    payload: GrantAdminRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> GrantAdminResponse:
    with request.app.state.db_pool.connection() as conn:
        return grant_admin_rights(conn, admin_id=session.user_id, target_user_id=payload.target_user_id)


@public_router.get("/admin/audit", response_model=list[AdminAuditDTO])
def public_admin_audit(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> list[AdminAuditDTO]:
    with request.app.state.db_pool.connection() as conn:
        return list_admin_audit(conn, admin_id=session.user_id)


@internal_router.post("/admin/rights/grant", response_model=GrantAdminResponse)
def internal_grant_admin(
    payload: GrantAdminRequest,
    request: Request,
    admin_id: int = Header(alias="X-TT-Acting-User", gt=0),
) -> GrantAdminResponse:
    with request.app.state.db_pool.connection() as conn:
        return grant_admin_rights(conn, admin_id=admin_id, target_user_id=payload.target_user_id)


@internal_router.post("/admin/location-checks/{check_id}/decision", response_model=LocationCheckResponse)
def internal_decide_location_check(
    check_id: int,
    payload: LocationCheckDecisionRequest,
    request: Request,
    admin_id: int = Header(alias="X-TT-Acting-User", gt=0),
    idempotency_key: str = Header(default="", alias="Idempotency-Key"),
) -> LocationCheckResponse:
    with request.app.state.db_pool.connection() as conn:
        return decide_location_check(
            conn,
            admin_id=admin_id,
            check_id=check_id,
            approved=payload.approved,
            comment_admin=payload.comment_admin,
            idempotency_key=idempotency_key,
        )
