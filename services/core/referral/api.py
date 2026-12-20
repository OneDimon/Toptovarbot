from fastapi import APIRouter, Depends, Query, Request

from core.auth import require_service_token
from core.auth.security import SessionUser, get_current_session
from core.referral.monthly import run_monthly_referral_calculation
from core.referral.operations import get_referral_summary, get_referral_tree
from core.referral.schemas import (
    MonthlyRunRequest,
    MonthlyRunResponse,
    ReferralSummaryDTO,
    ReferralTreeResponse,
)

public_router = APIRouter(prefix="/api/v1/referral", tags=["referral"])
internal_router = APIRouter(
    prefix="/internal/v1/referral",
    tags=["referral"],
    dependencies=[Depends(require_service_token)],
)


@public_router.get("/me", response_model=ReferralSummaryDTO)
def public_get_my_referral_summary(
    request: Request,
    session: SessionUser = Depends(get_current_session),
) -> ReferralSummaryDTO:
    with request.app.state.db_pool.connection() as conn:
        return get_referral_summary(conn, session.user_id)


@public_router.get("/tree", response_model=ReferralTreeResponse)
def public_get_referral_tree(
    request: Request,
    user_id: int | None = Query(default=None, gt=0),
    max_level: int = Query(default=8, ge=1, le=8),
    max_nodes: int = Query(default=200, ge=1, le=500),
    session: SessionUser = Depends(get_current_session),
) -> ReferralTreeResponse:
    with request.app.state.db_pool.connection() as conn:
        return get_referral_tree(
            conn,
            actor_user_id=session.user_id,
            target_user_id=user_id,
            max_level=max_level,
            max_nodes=max_nodes,
        )


@internal_router.get("/{user_id}/summary", response_model=ReferralSummaryDTO)
def internal_get_referral_summary(
    user_id: int,
    request: Request,
) -> ReferralSummaryDTO:
    with request.app.state.db_pool.connection() as conn:
        return get_referral_summary(conn, user_id)


@internal_router.post("/monthly-run", response_model=MonthlyRunResponse)
def internal_run_monthly_referral(
    payload: MonthlyRunRequest,
    request: Request,
) -> MonthlyRunResponse:
    with request.app.state.db_pool.connection() as conn:
        result = run_monthly_referral_calculation(conn, period_key=payload.period_key)
        return MonthlyRunResponse.model_validate(result)
