from fastapi import APIRouter, Depends, Request

from core.auth.security import SessionUser, get_current_session, require_csrf_and_origin
from core.auth.service import require_service_token
from core.errors import CoreError
from core.survey.operations import (
    cancel_survey,
    create_survey,
    get_seller_requests,
    get_survey_results,
    process_survey_outbox,
    respond_to_assignment,
)
from core.survey.schemas import (
    CreateSurveyRequest,
    OutboxProcessResponse,
    SellerAssignmentItem,
    SellerRespondRequest,
    SellerResponseOut,
    SurveyResponse,
    SurveyResultsResponse,
)
from core.users.roles import require_ready_role

public_router = APIRouter(prefix="/api/v1/surveys", tags=["surveys"])
internal_router = APIRouter(
    prefix="/internal/v1/surveys",
    tags=["surveys"],
    dependencies=[Depends(require_service_token)],
)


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
        return create_survey(conn, buyer_id=session.user_id, payload=payload)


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
        return cancel_survey(conn, survey_id=survey_id, buyer_id=session.user_id)


@public_router.get("/seller/requests", response_model=list[SellerAssignmentItem])
def public_seller_requests(
    request: Request,
    status: str | None = None,
    session: SessionUser = Depends(get_current_session),
) -> list[SellerAssignmentItem]:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        require_ready_role(conn, session.user_id, "seller")
        return get_seller_requests(conn, seller_id=session.user_id, status=status)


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
        return create_survey(conn, buyer_id=payload.buyer_id, payload=payload)


@internal_router.post("/{survey_id}/cancel", response_model=SurveyResponse)
def internal_cancel_survey(
    survey_id: int,
    buyer_id: int,
    request: Request,
) -> SurveyResponse:
    db_pool = request.app.state.db_pool
    with db_pool.connection() as conn:
        return cancel_survey(conn, survey_id=survey_id, buyer_id=buyer_id)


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
        return process_survey_outbox(conn)
