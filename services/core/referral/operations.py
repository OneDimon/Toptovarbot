import os

from psycopg import Connection

from core.errors import CoreError
from core.referral.coral_rules import RANK_SPECS, is_director_rank
from core.referral.repository import ReferralRepository
from core.referral.schemas import (
    AdminReferralRootsResponse,
    DirectReferralDTO,
    NextRankDTO,
    ReferralChildrenPageResponse,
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


def _count_director_branches(
    conn: Connection,
    repository: ReferralRepository,
    user_id: int,
) -> int:
    rows = repository.get_subtree_rows(conn, user_id, max_level=8)
    branch_root_by_uid: dict[int, int] = {}
    dir_branch_roots: set[int] = set()
    for item in rows:
        uid = int(item["user_id"])
        ref_id = int(item["referrer_id"]) if item.get("referrer_id") is not None else None
        lvl = int(item.get("level") or 1)
        if lvl == 1 or ref_id == user_id:
            branch_root = uid
        else:
            branch_root = branch_root_by_uid.get(ref_id or 0, uid)
        branch_root_by_uid[uid] = branch_root
        item_status = str(item.get("status") or "ASSISTANT")
        item_points = int(item.get("points") or 0)
        if is_director_rank(item_status) and item_points >= 70:
            dir_branch_roots.add(branch_root)
    return len(dir_branch_roots)


def get_referral_summary(
    conn: Connection,
    user_id: int,
    *,
    q: str = "",
    status: str = "",
    active: str = "",
    sort: str = "points_desc",
    limit: int = 100,
    offset: int = 0,
    repo: ReferralRepository | None = None,
) -> ReferralSummaryDTO:
    repository = repo or ReferralRepository()
    row = repository.get_user_referral(conn, user_id)
    has_record = row is not None
    status_val = (row.get("status") if row else None) or "ASSISTANT"
    points = int((row.get("points") if row else 0) or 0)
    group_points = int((row.get("group_points") if row else 0) or 0)
    sop = int((row.get("sop") if row else 0) or 0)
    nso = int((row.get("nso") if row else 0) or 0)
    lgo = int((row.get("lgo") if row else 0) or 0)
    sgo = int((row.get("sgo") if row else 0) or 0)
    locked_min_rank = str((row.get("locked_min_rank") if row else None) or "ASSISTANT")
    nso_effective = nso if nso > 0 else sop
    balance = int((row.get("balance") if row else 0) or 0)
    invite_link = _build_invite_link(row.get("link") if row else None, user_id)

    total_direct_count, active_direct_count = repository.count_direct_referrals(
        conn, user_id, q=q, status=status, active=active
    )
    direct_rows = repository.list_direct_referrals(
        conn,
        user_id,
        limit=limit,
        offset=offset,
        q=q,
        status=status,
        active=active,
        sort=sort,
    )
    direct_referrals: list[DirectReferralDTO] = []
    for item in direct_rows:
        item_points = int(item.get("points") or 0)
        item_group_points = int(item.get("group_points") or 0)
        active = _is_active(item_points, item_group_points)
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

    cur_cfg = repository.get_rank_config(conn, status_val)
    spec = RANK_SPECS.get(status_val, RANK_SPECS["ASSISTANT"])
    min_lo_month = int(cur_cfg["min_lo_month"]) if cur_cfg is not None else spec.min_lo_month
    month_subscription_cost = (
        int(cur_cfg["subscription_cost"]) if cur_cfg is not None else spec.subscription_cost
    )
    min_lgo_month = int(cur_cfg["min_lgo_month"]) if cur_cfg is not None else spec.min_lgo_month
    min_nso_cur = int(cur_cfg["min_nso"]) if cur_cfg is not None else spec.min_nso
    min_dir_branches_cur = (
        int(cur_cfg.get("min_director_branches") or 0)
        if cur_cfg is not None
        else spec.min_director_branches
    )
    is_active_month = (
        _is_active(points, group_points) if status_val == "ASSISTANT" else points >= min_lo_month
    )

    next_rank_row = repository.get_next_rank(conn, status_val)
    next_br_req = int(next_rank_row.get("min_director_branches") or 0) if next_rank_row else 0
    dir_branches_count = 0
    if has_record and (min_dir_branches_cur > 0 or next_br_req > 0):
        dir_branches_count = _count_director_branches(conn, repository, user_id)

    keep_rank_shortfall = {
        "lo_remaining": max(0, min_lo_month - points),
        "lgo_remaining": max(0, min_lgo_month - lgo) if min_lgo_month > 0 else 0,
        "nso_remaining": max(0, min_nso_cur - nso_effective),
        "branches_remaining": max(0, min_dir_branches_cur - dir_branches_count),
    }

    next_rank: NextRankDTO | None = None
    next_rank_shortfall: dict[str, int] | None = None
    if next_rank_row is not None:
        min_nso = int(next_rank_row["min_nso"])
        nso_remaining = max(0, min_nso - nso_effective)
        next_rank = NextRankDTO(
            rank_name=str(next_rank_row["rank_name"]),
            min_nso=min_nso,
            nso_remaining=nso_remaining,
            subscription_cost=int(next_rank_row["subscription_cost"]),
        )
        next_lo_req = int(next_rank_row.get("min_lo_month") or 0)
        next_lgo_req = int(next_rank_row.get("min_lgo_month") or 0)
        next_rank_shortfall = {
            "lo_remaining": max(0, next_lo_req - points),
            "lgo_remaining": max(0, next_lgo_req - lgo) if next_lgo_req > 0 else 0,
            "nso_remaining": nso_remaining,
            "branches_remaining": max(0, next_br_req - dir_branches_count),
        }

    return ReferralSummaryDTO(
        user_id=user_id,
        has_referral_record=has_record,
        invite_link=invite_link,
        status=status_val,
        last_status=row.get("last_status") if row else None,
        potential_status=row.get("potential_status") if row else None,
        balance=balance,
        points=points,
        group_points=group_points,
        sop=sop,
        nso=nso,
        lgo=lgo,
        sgo=sgo,
        locked_min_rank=locked_min_rank,
        min_lo_month=min_lo_month,
        month_subscription_cost=month_subscription_cost,
        is_active_month=is_active_month,
        keep_rank_shortfall=keep_rank_shortfall,
        next_rank_shortfall=next_rank_shortfall,
        total_direct=total_direct_count,
        active_direct=active_direct_count,
        inactive_direct=max(0, total_direct_count - active_direct_count),
        next_rank=next_rank,
        direct_referrals=direct_referrals,
    )


def _row_to_tree_node(row: dict, *, level: int, fallback_referrer_id: int | None = None) -> ReferralTreeNodeDTO:
    uid = int(row["user_id"])
    pts = int(row.get("points") or 0)
    gpts = int(row.get("group_points") or 0)
    child_cnt = int(row.get("children_count") or 0)
    return ReferralTreeNodeDTO(
        id=uid,
        user_id=uid,
        referrer_id=(
            int(row["referrer_id"])
            if row.get("referrer_id") is not None
            else fallback_referrer_id
        ),
        name=str(row["name"]),
        level=level,
        status=str(row["status"]),
        last_status=row.get("last_status"),
        potential_status=row.get("potential_status"),
        points=pts,
        group_points=gpts,
        sop=int(row.get("sop") or 0),
        active=_is_active(pts, gpts),
        children_count=child_cnt,
        has_more_children=child_cnt > 0,
        children=[],
    )


def get_referral_tree(
    conn: Connection,
    *,
    actor_user_id: int,
    target_user_id: int | None = None,
    max_level: int = 8,
    max_nodes: int = 200,
    children_limit: int | None = None,
    q: str = "",
    status: str = "",
    active: str = "",
    sort: str = "points_desc",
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

    if children_limit is not None:
        total_matching, child_rows = repository.list_children_page(
            conn,
            root_id,
            q=q,
            status=status,
            active=active,
            sort=sort,
            limit=children_limit,
            offset=0,
        )
        for row in child_rows:
            root_node.children.append(
                _row_to_tree_node(row, level=1, fallback_referrer_id=root_id)
            )
        root_node.children_count = total_matching
        root_node.has_more_children = total_matching > len(root_node.children)
        return ReferralTreeResponse(
            root_user_id=root_id,
            total_nodes=1 + len(root_node.children),
            max_depth=1 if root_node.children else 0,
            tree=[root_node],
        )

    rows = repository.get_subtree_rows(conn, root_id, max_level=max_level, max_nodes=max_nodes)
    nodes_by_id: dict[int, ReferralTreeNodeDTO] = {root_id: root_node}
    visited: set[int] = {root_id}
    max_depth = 0

    for row in rows:
        uid = int(row["user_id"])
        if uid in visited:
            continue
        visited.add(uid)
        lvl = int(row.get("level") or 1)
        if lvl > max_depth:
            max_depth = lvl
        node = _row_to_tree_node(row, level=lvl)
        nodes_by_id[uid] = node
        parent = nodes_by_id.get(node.referrer_id) if node.referrer_id is not None else None
        if parent is not None:
            parent.children.append(node)

    children_counts = repository.count_children_for_users(conn, list(nodes_by_id.keys()))
    for uid, node in nodes_by_id.items():
        actual_count = children_counts.get(uid, len(node.children))
        node.children_count = actual_count
        node.has_more_children = actual_count > len(node.children)

    return ReferralTreeResponse(
        root_user_id=root_id,
        total_nodes=len(nodes_by_id),
        max_depth=max_depth,
        tree=[root_node],
    )


def get_referral_tree_children(
    conn: Connection,
    *,
    actor_user_id: int,
    parent_id: int,
    limit: int = 10,
    offset: int = 0,
    q: str = "",
    status: str = "",
    active: str = "",
    sort: str = "points_desc",
    repo: ReferralRepository | None = None,
) -> ReferralChildrenPageResponse:
    repository = repo or ReferralRepository()
    if parent_id != actor_user_id:
        actor_rights = repository.get_user_rights(conn, actor_user_id)
        if actor_rights != "admin" and not repository.is_in_subtree(conn, actor_user_id, parent_id):
            raise CoreError("forbidden", "Доступ к чужому реферальному дереву запрещён", 403)

    total, rows = repository.list_children_page(
        conn,
        parent_id,
        q=q,
        status=status,
        active=active,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    items = [
        _row_to_tree_node(row, level=1, fallback_referrer_id=parent_id)
        for row in rows
    ]
    return ReferralChildrenPageResponse(
        parent_id=parent_id,
        total=total,
        offset=offset,
        limit=limit,
        has_more=(offset + len(items)) < total,
        items=items,
    )


def get_admin_referral_roots(
    conn: Connection,
    *,
    actor_user_id: int,
    q: str = "",
    status: str = "",
    active: str = "",
    sort: str = "points_desc",
    limit: int = 20,
    offset: int = 0,
    children_limit: int = 10,
    repo: ReferralRepository | None = None,
) -> AdminReferralRootsResponse:
    repository = repo or ReferralRepository()
    actor_rights = repository.get_user_rights(conn, actor_user_id)
    if actor_rights != "admin":
        raise CoreError("forbidden", "Требуются права администратора", 403)

    total_referral_users = repository.count_all_referrals(conn)
    mode, total, rows = repository.list_admin_tree_entries(
        conn,
        q=q,
        status=status,
        active=active,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    items = [_row_to_tree_node(row, level=0) for row in rows]

    if mode == "roots" and len(items) == 1 and items[0].children_count > 0 and children_limit > 0:
        total_children, child_rows = repository.list_children_page(
            conn,
            items[0].user_id,
            limit=children_limit,
            offset=0,
            sort=sort,
        )
        items[0].children = [
            _row_to_tree_node(child_row, level=1, fallback_referrer_id=items[0].user_id)
            for child_row in child_rows
        ]
        items[0].children_count = total_children
        items[0].has_more_children = total_children > len(items[0].children)

    return AdminReferralRootsResponse(
        mode=mode,
        total_referral_users=total_referral_users,
        total=total,
        offset=offset,
        limit=limit,
        has_more=(offset + len(items)) < total,
        items=items,
    )
