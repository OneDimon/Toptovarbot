from typing import Literal

from pydantic import BaseModel, Field


class NextRankDTO(BaseModel):
    rank_name: str
    min_nso: int
    nso_remaining: int
    subscription_cost: int


class DirectReferralDTO(BaseModel):
    user_id: int
    name: str
    status: str
    points: int
    group_points: int
    sop: int
    active: bool
    rating_avg: float = 0.0
    rating_count: int = 0


class ReferralSummaryDTO(BaseModel):
    user_id: int
    has_referral_record: bool
    invite_link: str
    status: str
    last_status: str | None = None
    potential_status: str | None = None
    balance: int = 0
    points: int = 0
    group_points: int = 0
    sop: int = 0
    nso: int = 0
    lgo: int = 0
    sgo: int = 0
    locked_min_rank: str = "ASSISTANT"
    min_lo_month: int = 0
    month_subscription_cost: int = 20
    is_active_month: bool = False
    keep_rank_shortfall: dict[str, int] | None = None
    next_rank_shortfall: dict[str, int] | None = None
    total_direct: int = 0
    active_direct: int = 0
    inactive_direct: int = 0
    next_rank: NextRankDTO | None = None
    direct_referrals: list[DirectReferralDTO] = []


class MonthlyRunRequest(BaseModel):
    period_key: str = Field(..., min_length=1, max_length=32)


class MonthlyRunResponse(BaseModel):
    period_key: str
    processed: int
    total_lo: int = 0
    total_bonus: float
    payout_capped: bool = False
    payout_scale: float = 1.0
    self_alerts_count: int = 0
    upline_alerts_count: int = 0
    idempotent_replay: bool = False


class ReferralTreeNodeDTO(BaseModel):
    id: int
    user_id: int
    referrer_id: int | None = None
    name: str
    level: int
    status: str
    last_status: str | None = None
    potential_status: str | None = None
    points: int = 0
    group_points: int = 0
    sop: int = 0
    active: bool = False
    children_count: int = 0
    has_more_children: bool = False
    children: list["ReferralTreeNodeDTO"] = []


ReferralTreeNodeDTO.model_rebuild()


class ReferralTreeResponse(BaseModel):
    root_user_id: int
    total_nodes: int
    max_depth: int
    tree: list[ReferralTreeNodeDTO]


class ReferralChildrenPageResponse(BaseModel):
    parent_id: int
    total: int = 0
    offset: int = 0
    limit: int = 10
    has_more: bool = False
    items: list[ReferralTreeNodeDTO] = Field(default_factory=list)


class AdminReferralRootsResponse(BaseModel):
    mode: Literal["roots", "search"] = "roots"
    total_referral_users: int = 0
    total: int = 0
    offset: int = 0
    limit: int = 20
    has_more: bool = False
    items: list[ReferralTreeNodeDTO] = Field(default_factory=list)
