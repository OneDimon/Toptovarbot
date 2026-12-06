from pydantic import BaseModel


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
    total_direct: int = 0
    active_direct: int = 0
    inactive_direct: int = 0
    next_rank: NextRankDTO | None = None
    direct_referrals: list[DirectReferralDTO] = []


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
    children: list["ReferralTreeNodeDTO"] = []


ReferralTreeNodeDTO.model_rebuild()


class ReferralTreeResponse(BaseModel):
    root_user_id: int
    total_nodes: int
    max_depth: int
    tree: list[ReferralTreeNodeDTO]
