import os

from psycopg import Connection

from core.errors import CoreError
from core.referral.repository import ReferralRepository
from core.referral.schemas import (
    DirectReferralDTO,
    NextRankDTO,
    ReferralSummaryDTO,
    ReferralTreeNodeDTO,
    ReferralTreeResponse,
)

BOT_USERNAME = os.getenv("BOT_USERNAME", "BotTovarks_bot")


def _build_invite_link(raw_link: str | None, user_id: int) -> str:
    value = (raw_link or "").strip()
    if value.startswith("http://") or value.startswith("https://"):
        return value
    code = value or str(user_id)
    return f"https://t.me/{BOT_USERNAME}?start={code}"


def _is_active(points: int | None, group_points: int | None) -> bool:
    return (points or 0) > 0 or (group_points or 0) > 0


def get_referral_summary(
    conn: Connection,
    user_id: int,
    *,
    repo: ReferralRepository | None = None,
) -> ReferralSummaryDTO:
    repository = repo or ReferralRepository()
    row = repository.get_user_referral(conn, user_id)
    has_record = row is not None
    status = (row.get("status") if row else None) or "ASSISTANT"
    points = int((row.get("points") if row else 0) or 0)
    group_points = int((row.get("group_points") if row else 0) or 0)
    sop = int((row.get("sop") if row else 0) or 0)
    balance = int((row.get("balance") if row else 0) or 0)
    invite_link = _build_invite_link(row.get("link") if row else None, user_id)

    direct_rows = repository.list_direct_referrals(conn, user_id)
    direct_referrals: list[DirectReferralDTO] = []
    active_count = 0
    for item in direct_rows:
        item_points = int(item.get("points") or 0)
        item_group_points = int(item.get("group_points") or 0)
        active = _is_active(item_points, item_group_points)
        if active:
            active_count += 1
        direct_referrals.append(
            DirectReferralDTO(
                user_id=int(item["user_id"]),
                name=str(item["name"]),
                status=str(item["status"]),
                points=item_points,
                group_points=item_group_points,
                sop=int(item.get("sop") or 0),
                active=active,
                rating_avg=float(item.get("rating_avg") or 0.0),
                rating_count=int(item.get("rating_count") or 0),
            )
        )

    next_rank_row = repository.get_next_rank(conn, status)
    next_rank: NextRankDTO | None = None
    if next_rank_row is not None:
        min_nso = int(next_rank_row["min_nso"])
        next_rank = NextRankDTO(
            rank_name=str(next_rank_row["rank_name"]),
            min_nso=min_nso,
            nso_remaining=max(0, min_nso - sop),
            subscription_cost=int(next_rank_row["subscription_cost"]),
        )

    return ReferralSummaryDTO(
        user_id=user_id,
        has_referral_record=has_record,
        invite_link=invite_link,
        status=status,
        last_status=row.get("last_status") if row else None,
        potential_status=row.get("potential_status") if row else None,
        balance=balance,
        points=points,
        group_points=group_points,
        sop=sop,
        total_direct=len(direct_referrals),
        active_direct=active_count,
        inactive_direct=len(direct_referrals) - active_count,
        next_rank=next_rank,
        direct_referrals=direct_referrals,
    )


def get_referral_tree(
    conn: Connection,
    *,
    actor_user_id: int,
    target_user_id: int | None = None,
    max_level: int = 8,
    repo: ReferralRepository | None = None,
) -> ReferralTreeResponse:
    repository = repo or ReferralRepository()
    root_id = target_user_id if target_user_id is not None else actor_user_id
    if root_id != actor_user_id:
        actor_rights = repository.get_user_rights(conn, actor_user_id)
        if actor_rights != "admin":
            raise CoreError("forbidden", "Доступ к чужому реферальному дереву запрещён", 403)
    root_row = repository.get_user_referral(conn, root_id)
    if root_row is not None:
        root_name = (root_row.get("name") or "").strip() or f"Пользователь {root_id}"
        root_points = int(root_row.get("points") or 0)
        root_group_points = int(root_row.get("group_points") or 0)
        root_node = ReferralTreeNodeDTO(
            id=root_id,
            user_id=root_id,
            referrer_id=int(root_row["referrer_id"]) if root_row.get("referrer_id") is not None else None,
            name=root_name,
            level=0,
            status=str(root_row.get("status") or "ASSISTANT"),
            last_status=root_row.get("last_status"),
            potential_status=root_row.get("potential_status"),
            points=root_points,
            group_points=root_group_points,
            sop=int(root_row.get("sop") or 0),
            active=_is_active(root_points, root_group_points),
            children=[],
        )
    else:
        fallback_name = repository.get_user_name(conn, root_id)
        root_node = ReferralTreeNodeDTO(
            id=root_id,
            user_id=root_id,
            referrer_id=None,
            name=fallback_name or f"Пользователь {root_id}",
            level=0,
            status="ASSISTANT",
            last_status=None,
            potential_status=None,
            points=0,
            group_points=0,
            sop=0,
            active=False,
            children=[],
        )

    rows = repository.get_subtree_rows(conn, root_id, max_level=max_level)
    nodes_by_id: dict[int, ReferralTreeNodeDTO] = {root_id: root_node}
    visited: set[int] = {root_id}
    max_depth = 0

    for row in rows:
        uid = int(row["user_id"])
        if uid in visited:
            continue
        visited.add(uid)
        pts = int(row.get("points") or 0)
        gpts = int(row.get("group_points") or 0)
        lvl = int(row.get("level") or 1)
        if lvl > max_depth:
            max_depth = lvl
        node = ReferralTreeNodeDTO(
            id=uid,
            user_id=uid,
            referrer_id=int(row["referrer_id"]) if row.get("referrer_id") is not None else None,
            name=str(row["name"]),
            level=lvl,
            status=str(row["status"]),
            last_status=row.get("last_status"),
            potential_status=row.get("potential_status"),
            points=pts,
            group_points=gpts,
            sop=int(row.get("sop") or 0),
            active=_is_active(pts, gpts),
            children=[],
        )
        nodes_by_id[uid] = node
        parent = nodes_by_id.get(node.referrer_id) if node.referrer_id is not None else None
        if parent is not None:
            parent.children.append(node)

    return ReferralTreeResponse(
        root_user_id=root_id,
        total_nodes=len(nodes_by_id),
        max_depth=max_depth,
        tree=[root_node],
    )
