import os
from pathlib import Path
import re
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, UploadFile
from fastapi.responses import FileResponse

from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.auth.service import require_service_token
from core.errors import CoreError
from core.seller.media import MAX_PHOTO_BYTES, store_media_bytes
from core.survey import dispatch_queue
from core.survey.operations import (
    cancel_survey,
    create_survey,
    get_buyer_surveys,
    get_seller_pending_count,
    get_seller_requests,
    get_survey_results,
    get_survey_window,
    process_survey_outbox,
    respond_to_assignment,
)
from core.survey.schemas import (
    BuyerSurveyHistoryResponse,
    SurveyPhotoUpload,
    CreateSurveyRequest,
    OutboxProcessResponse,
    SellerAssignmentItem,
    SellerRequestsCountResponse,
    SellerRespondRequest,
    SellerResponseOut,
    SurveyResponse,
    SurveyResultsResponse,
    SurveyWindowResponse,
)
from core.users.roles import require_ready_role

public_router = APIRouter(prefix="/api/v1/surveys", tags=["surveys"])
internal_router = APIRouter(
    prefix="/internal/v1/surveys",
    tags=["surveys"],
    dependencies=[Depends(require_service_token)],
)

SURVEY_PHOTO_PREFIX = "/api/v1/surveys/photos/"
_SAFE_IMG_PATH_RE = re.compile(
    r"^img/(?:[^/\\\s]+/)*[^/.\\\s][^/\\\s]*\.(?:jpg|jpeg|png|webp)$",
    re.IGNORECASE,
)


def _is_safe_img_path(value: str) -> bool:
    return ".." not in value and "\\" not in value and bool(_SAFE_IMG_PATH_RE.fullmatch(value))


def _is_safe_http_url(value: str) -> bool:
    return (
        value.lower().startswith(("http://", "https://"))
        and not any(ch.isspace() for ch in value)
        and len(value) > 12
    )


@public_router.post(
    "/photos", status_code=201, dependencies=[Depends(require_csrf_and_origin)],
)
async def upload_survey_photo(
    request: Request, file: UploadFile, session: SessionUser = Depends(get_current_session),
) -> SurveyPhotoUpload:
    raw = await file.read(MAX_PHOTO_BYTES + 1)
    with request.app.state.db_pool.connection() as conn:
        try:
            require_ready_role(conn, session.user_id, "buyer")
        except CoreError:
            require_ready_role(conn, session.user_id, "seller")
        media = store_media_bytes(
            conn, owner_user_id=session.user_id, raw_bytes=raw,
            declared_content_type=file.content_type, namespace="survey",
        )
    return SurveyPhotoUpload(photo_url=f"/api/v1/surveys/photos/{media['id']}")


@public_router.get("/photos/{media_id}", response_class=FileResponse)
def read_survey_photo(
    media_id: UUID, request: Request, session: SessionUser = Depends(get_current_session),
) -> FileResponse:
    photo_url = f"/api/v1/surveys/photos/{media_id}"
    with request.app.state.db_pool.connection() as conn:
        media = conn.execute(
            """
            SELECT storage_key, content_type FROM core_media
            WHERE id = %s AND starts_with(storage_key, 'survey/')
              AND (
                owner_user_id = %s
                OR EXISTS (
                  SELECT 1 FROM core_surveys s
                  JOIN core_survey_assignments a ON a.survey_id = s.id
                  WHERE s.photo_url = %s AND a.seller_id = %s
                )
                OR EXISTS (
                  SELECT 1 FROM core_survey_responses r
                  JOIN core_surveys s ON s.id = r.survey_id
                  WHERE r.photo_url = %s AND s.buyer_id = %s
                )
              )
            """,
            (media_id, session.user_id, photo_url, session.user_id, photo_url, session.user_id),
        ).fetchone()
    if not media:
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    path = Path(os.getenv("CORE_MEDIA_DIR", "/tmp/toptovar_media")) / media["storage_key"]
    if not path.is_file():
        raise CoreError("photo_not_found", "Фото не найдено", 404)
    return FileResponse(path, media_type=media["content_type"], headers={"Cache-Control": "private, no-store"})


@public_router.post(
    "",
    response_model=SurveyResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_create_survey(
    payload: CreateSurveyRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SurveyResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        photo_url = payload.photo_url.strip()
        if not photo_url.startswith(SURVEY_PHOTO_PREFIX):
            raise CoreError("invalid_photo", "Необходимо загрузить фото товара", status_code=422)
        try:
            media_id = UUID(photo_url.removeprefix(SURVEY_PHOTO_PREFIX))
        except ValueError as exc:
            raise CoreError("invalid_photo", "Некорректный идентификатор фото", status_code=422) from exc
        owned = conn.execute(
            """SELECT 1 FROM core_media WHERE id = %s AND owner_user_id = %s
               AND starts_with(storage_key, 'survey/')""",
            (media_id, session.user_id),
        ).fetchone()
        if not owned:
            raise CoreError("invalid_photo", "Фото не найдено или не принадлежит пользователю", status_code=422)
        payload = payload.model_copy(update={"photo_url": SURVEY_PHOTO_PREFIX + str(media_id)})
        survey = create_survey(conn, buyer_id=session.user_id, payload=payload)
    if survey.status == "queued" and survey.scheduled_at is not None:
        dispatch_queue.enqueue(survey.id, survey.scheduled_at)
    return survey


@public_router.get("/window", response_model=SurveyWindowResponse)
def public_survey_window(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SurveyWindowResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        return get_survey_window(conn)


@public_router.get("/my", response_model=BuyerSurveyHistoryResponse)
def public_buyer_surveys(
    request: Request,
    status: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: SessionUser = Depends(get_current_session),
) -> BuyerSurveyHistoryResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        return get_buyer_surveys(
            conn,
            buyer_id=session.user_id,
            status=status,
            limit=limit,
            offset=offset,
        )


@public_router.post(
    "/{survey_id}/cancel",
    response_model=SurveyResponse,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_cancel_survey(
    survey_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SurveyResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        survey = cancel_survey(conn, survey_id=survey_id, buyer_id=session.user_id)
    if survey.scheduled_at is not None:
        dispatch_queue.remove([survey.id])
    return survey


@public_router.get("/seller/requests/count", response_model=SellerRequestsCountResponse)
def public_seller_requests_count(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SellerRequestsCountResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "seller")
        return get_seller_pending_count(conn, seller_id=session.user_id)


@public_router.get("/seller/requests", response_model=list[SellerAssignmentItem])
def public_seller_requests(
    request: Request,
    status: str | None = None,
    include_expired: bool = False,
    session: SessionUser = Depends(get_current_session),
) -> list[SellerAssignmentItem]:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "seller")
        return get_seller_requests(
            conn,
            seller_id=session.user_id,
            status=status,
            include_expired=include_expired,
        )


@public_router.post(
    "/assignments/{assignment_id}/respond",
    response_model=SellerResponseOut,
    dependencies=[Depends(require_csrf_and_origin)],
)
def public_respond_assignment(
    assignment_id: int,
    payload: SellerRespondRequest,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SellerResponseOut:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "seller")
        return respond_to_assignment(
            conn,
            assignment_id=assignment_id,
            seller_id=session.user_id,
            payload=payload,
        )


@public_router.get("/by-hash/{result_hash}", response_model=SurveyResultsResponse)
def public_results_by_hash(
    result_hash: str,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SurveyResultsResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        return get_survey_results(conn, result_hash=result_hash, buyer_id=session.user_id)


@public_router.get("/{survey_id}/results", response_model=SurveyResultsResponse)
def public_results_by_id(
    survey_id: int,
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> SurveyResultsResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "buyer")
        return get_survey_results(conn, survey_id=survey_id, buyer_id=session.user_id)


@internal_router.post("", response_model=SurveyResponse)
def internal_create_survey(
    payload: CreateSurveyRequest,
    request: Request,
) -> SurveyResponse:
    if payload.buyer_id is None:
        raise CoreError("validation_error", "buyer_id is required", status_code=422)
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        photo_url = payload.photo_url.strip()
        if photo_url.startswith(SURVEY_PHOTO_PREFIX):
            try:
                media_id = UUID(photo_url.removeprefix(SURVEY_PHOTO_PREFIX))
            except ValueError as exc:
                raise CoreError("invalid_photo", "Некорректный идентификатор фото", status_code=422) from exc
            exists = conn.execute(
                "SELECT 1 FROM core_media WHERE id = %s AND starts_with(storage_key, 'survey/')",
                (media_id,),
            ).fetchone()
            if not exists:
                raise CoreError("invalid_photo", "Фото не найдено", status_code=422)
            payload = payload.model_copy(update={"photo_url": SURVEY_PHOTO_PREFIX + str(media_id)})
        elif not (_is_safe_img_path(photo_url) or _is_safe_http_url(photo_url)):
            raise CoreError("invalid_photo", "Некорректная ссылка на фото товара", status_code=422)
        survey = create_survey(conn, buyer_id=payload.buyer_id, payload=payload, send_queue_notice=False)
    if survey.status == "queued" and survey.scheduled_at is not None:
        dispatch_queue.enqueue(survey.id, survey.scheduled_at)
    return survey


@internal_router.post("/{survey_id}/cancel", response_model=SurveyResponse)
def internal_cancel_survey(
    survey_id: int,
    buyer_id: int,
    request: Request,
) -> SurveyResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        survey = cancel_survey(conn, survey_id=survey_id, buyer_id=buyer_id)
    if survey.scheduled_at is not None:
        dispatch_queue.remove([survey.id])
    return survey


@internal_router.get("/seller/{seller_id}/requests", response_model=list[SellerAssignmentItem])
def internal_seller_requests(
    seller_id: int,
    request: Request,
    status: str | None = None,
) -> list[SellerAssignmentItem]:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return get_seller_requests(conn, seller_id=seller_id, status=status)


@internal_router.post(
    "/assignments/{assignment_id}/respond",
    response_model=SellerResponseOut,
)
def internal_respond_assignment(
    assignment_id: int,
    payload: SellerRespondRequest,
    request: Request,
) -> SellerResponseOut:
    if payload.seller_id is None:
        raise CoreError("validation_error", "seller_id is required", status_code=422)
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return respond_to_assignment(
            conn,
            assignment_id=assignment_id,
            seller_id=payload.seller_id,
            payload=payload,
        )


@internal_router.post("/outbox/process", response_model=OutboxProcessResponse)
def internal_process_outbox(request: Request) -> OutboxProcessResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        response, finished_ids = process_survey_outbox(conn)
    dispatch_queue.remove(finished_ids)
    return response
