from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

_CENT = Decimal("0.01")
_SCALE_QUANT = Decimal("0.000001")
_HUNDRED = Decimal("100")
_PART1_CEILING_PCT = Decimal("20")

RANK_ORDER: tuple[str, ...] = (
    "ASSISTANT",
    "STAR_1",
    "STAR_2",
    "STAR_3",
    "DIRECTOR",
    "SILVER_DIRECTOR",
    "GOLD_DIRECTOR",
    "EMERALD_DIRECTOR",
    "DIAMOND_DIRECTOR",
    "DIAMOND_PLUS",
    "BRONZE_MASTER",
    "SILVER_MASTER",
    "GOLD_MASTER",
    "PLATINUM_MASTER",
    "STAR_MASTER",
)

_RANK_INDEX_MAP: dict[str, int] = {name: idx for idx, name in enumerate(RANK_ORDER)}


@dataclass(frozen=True)
class RankSpec:
    rank_name: str
    sort_order: int
    min_nso: int
    min_lo_month: int
    min_lgo_month: int
    subscription_cost: int
    discount_lo_pct: Decimal
    discount_go_min_pct: Decimal
    discount_go_max_pct: Decimal
    min_director_branches: int
    min_master_branches: int
    min_directors_in_gens: int
    directors_gen_depth: int
    alt_directors_in_gens: int
    alt_min_sop: int
    requires_50_50_rule: bool
    super_bonus_pct: Decimal
    gen_rates_lgo: tuple[Decimal, ...]
    gen_rates_sgo: tuple[Decimal, ...]
    infinity_bonus_pct: Decimal
    is_director_rank: bool
    is_master_rank: bool


def _d(val: int | str) -> Decimal:
    return Decimal(str(val))


def _dtuple(vals: tuple[int, ...]) -> tuple[Decimal, ...]:
    return tuple(Decimal(v) for v in vals)


RANK_SPECS: dict[str, RankSpec] = {
    "ASSISTANT": RankSpec(
        "ASSISTANT", 0, 0, 0, 0, 20, _d(0), _d(0), _d(0),
        0, 0, 0, 0, 0, 0, False, _d(0), (), (), _d(0), False, False,
    ),
    "STAR_1": RankSpec(
        "STAR_1", 1, 0, 20, 0, 20, _d(5), _d(0), _d(0),
        0, 0, 0, 0, 0, 0, False, _d(0), (), (), _d(0), False, False,
    ),
    "STAR_2": RankSpec(
        "STAR_2", 2, 1000, 20, 0, 25, _d(10), _d(5), _d(5),
        0, 0, 0, 0, 0, 0, False, _d(0), (), (), _d(0), False, False,
    ),
    "STAR_3": RankSpec(
        "STAR_3", 3, 2000, 40, 0, 40, _d(15), _d(5), _d(10),
        0, 0, 0, 0, 0, 0, False, _d(0), (), (), _d(0), False, False,
    ),
    "DIRECTOR": RankSpec(
        "DIRECTOR", 4, 3000, 70, 500, 70, _d(20), _d(5), _d(15),
        0, 0, 0, 0, 0, 0, False, _d(25), (), (), _d(0), True, False,
    ),
    "SILVER_DIRECTOR": RankSpec(
        "SILVER_DIRECTOR", 5, 3000, 70, 500, 70, _d(20), _d(5), _d(15),
        1, 0, 1, 1, 0, 0, False, _d(25), _dtuple((9, 7)), _dtuple((9, 5)), _d(0), True, False,
    ),
    "GOLD_DIRECTOR": RankSpec(
        "GOLD_DIRECTOR", 6, 3000, 70, 500, 80, _d(20), _d(5), _d(15),
        2, 0, 3, 2, 2, 2400, False, _d(20), _dtuple((9, 7, 5)), _dtuple((9, 5, 3)), _d(0), True, False,
    ),
    "EMERALD_DIRECTOR": RankSpec(
        "EMERALD_DIRECTOR", 7, 3000, 70, 500, 90, _d(20), _d(5), _d(15),
        3, 0, 6, 3, 4, 4800, False, _d(20), _dtuple((9, 7, 5, 5)), _dtuple((9, 5, 3, 3)), _d(0), True, False,
    ),
    "DIAMOND_DIRECTOR": RankSpec(
        "DIAMOND_DIRECTOR", 8, 3000, 100, 500, 100, _d(20), _d(5), _d(15),
        4, 0, 12, 5, 8, 9600, True, _d(20), _dtuple((9, 7, 5, 5, 5)), _dtuple((9, 5, 3, 3, 3)), _d(1), True, False,
    ),
    "DIAMOND_PLUS": RankSpec(
        "DIAMOND_PLUS", 9, 3000, 100, 500, 110, _d(20), _d(5), _d(15),
        4, 0, 18, 5, 12, 14400, True, _d(20), _dtuple((10, 7, 5, 5, 5)), _dtuple((10, 5, 3, 3, 3)), _d(2), True, False,
    ),
    "BRONZE_MASTER": RankSpec(
        "BRONZE_MASTER", 10, 3000, 100, 500, 120, _d(20), _d(5), _d(15),
        5, 0, 24, 6, 16, 19200, True, _d(20), _dtuple((11, 7, 5, 5, 5, 4)), _dtuple((11, 5, 3, 3, 3, 2)), _d(3), True, True,
    ),
    "SILVER_MASTER": RankSpec(
        "SILVER_MASTER", 11, 3000, 100, 500, 140, _d(20), _d(5), _d(15),
        5, 1, 36, 6, 24, 28800, True, _d(20), _dtuple((12, 7, 5, 5, 5, 4)), _dtuple((12, 5, 3, 3, 3, 2)), _d(4), True, True,
    ),
    "GOLD_MASTER": RankSpec(
        "GOLD_MASTER", 12, 3000, 100, 500, 160, _d(20), _d(5), _d(15),
        7, 3, 0, 0, 0, 0, False, _d(20), _dtuple((13, 7, 5, 5, 5, 4)), _dtuple((13, 5, 3, 3, 3, 2)), _d(5), True, True,
    ),
    "PLATINUM_MASTER": RankSpec(
        "PLATINUM_MASTER", 13, 3000, 100, 0, 180, _d(20), _d(5), _d(15),
        7, 6, 0, 0, 0, 0, False, _d(20), _dtuple((14, 7, 5, 5, 5, 4)), _dtuple((14, 5, 3, 3, 3, 2)), _d(6), True, True,
    ),
    "STAR_MASTER": RankSpec(
        "STAR_MASTER", 14, 3000, 100, 0, 200, _d(20), _d(5), _d(15),
        10, 10, 0, 0, 0, 0, False, _d(20), _dtuple((15, 7, 5, 5, 5, 4)), _dtuple((15, 5, 3, 3, 3, 2)), _d(7), True, True,
    ),
}

_PART2_RANKS_DESC: tuple[str, ...] = tuple(reversed(RANK_ORDER[5:]))


def normalize_rank(rank: str | None) -> str:
    if rank and rank in _RANK_INDEX_MAP:
        return rank
    return "ASSISTANT"


def rank_index(rank: str | None) -> int:
    return _RANK_INDEX_MAP.get(rank or "ASSISTANT", 0)


def max_rank(a: str | None, b: str | None) -> str:
    return RANK_ORDER[max(rank_index(a), rank_index(b))]


def min_rank(a: str | None, b: str | None) -> str:
    return RANK_ORDER[min(rank_index(a), rank_index(b))]


def is_director_rank(rank: str | None) -> bool:
    return RANK_SPECS[normalize_rank(rank)].is_director_rank


def is_master_rank(rank: str | None) -> bool:
    return RANK_SPECS[normalize_rank(rank)].is_master_rank


def compute_sgo(lgo: int) -> int:
    return max(0, min(int(lgo), 1200) - 600)


def compute_locked_min_rank(prev_locked: str | None, history_ranks: list[str]) -> str:
    base_locked = normalize_rank(prev_locked)
    if len(history_ranks) >= 3:
        last_three = [normalize_rank(r) for r in history_ranks[-3:]]
        three_month_floor = min(last_three, key=rank_index)
        return max_rank(base_locked, three_month_floor)
    return base_locked


def _quantize_money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _qualifies_part1_rank(lo: int, nso: int) -> str:
    if nso >= 3000 and lo >= 70:
        return "DIRECTOR"
    if nso >= 2000 and lo >= 40:
        return "STAR_3"
    if nso >= 1000 and lo >= 20:
        return "STAR_2"
    if lo >= 20:
        return "STAR_1"
    return "ASSISTANT"


def _qualifies_part2_spec(
    spec: RankSpec,
    *,
    lo: int,
    nso: int,
    lgo: int,
    rule8_exempt: bool,
    dir_branches: int,
    mast_branches: int,
    branch_dirs_by_depth: dict[int, list[int]],
    branch_sops: list[int],
    total_sop: int,
) -> bool:
    if nso < spec.min_nso or lo < spec.min_lo_month:
        return False
    if spec.min_lgo_month > 0 and lgo < spec.min_lgo_month and not rule8_exempt:
        return False
    if dir_branches < spec.min_director_branches:
        return False
    if mast_branches < spec.min_master_branches:
        return False

    depth = spec.directors_gen_depth
    if spec.min_directors_in_gens > 0 and depth > 0:
        per_branch_dirs = branch_dirs_by_depth.get(depth, [])
        total_dirs = sum(per_branch_dirs)
        max_branch_dirs = max(per_branch_dirs, default=0)

        std_ok = total_dirs >= spec.min_directors_in_gens and (
            not spec.requires_50_50_rule
            or (total_dirs - max_branch_dirs) * 2 >= spec.min_directors_in_gens
        )

        alt_ok = False
        if spec.alt_directors_in_gens > 0 and spec.alt_min_sop > 0:
            max_branch_sop = max(branch_sops, default=0)
            alt_dirs_ok = total_dirs >= spec.alt_directors_in_gens and (
                not spec.requires_50_50_rule
                or (total_dirs - max_branch_dirs) * 2 >= spec.alt_directors_in_gens
            )
            alt_sop_ok = total_sop >= spec.alt_min_sop and (
                not spec.requires_50_50_rule
                or (total_sop - max_branch_sop) * 2 >= spec.alt_min_sop
            )
            alt_ok = alt_dirs_ok and alt_sop_ok

        if not (std_ok or alt_ok):
            return False

    return True


def _sanitize_forest(
    node_ids: list[int],
    raw_parents: dict[int, int | None],
) -> tuple[dict[int, int | None], dict[int, list[int]], list[int]]:
    """Build cycle-free parent/children structures and iterative post-order list."""
    parent_of: dict[int, int | None] = {}
    for uid in node_ids:
        ref = raw_parents.get(uid)
        if ref is None or ref == uid or ref not in raw_parents:
            parent_of[uid] = None
        else:
            parent_of[uid] = ref

    # Break any remaining cycles deterministically
    state: dict[int, int] = {}  # 0=unvisited, 1=visiting, 2=done
    for uid in node_ids:
        if state.get(uid, 0) != 0:
            continue
        path: list[int] = []
        path_set: set[int] = set()
        curr: int | None = uid
        while curr is not None and state.get(curr, 0) == 0:
            state[curr] = 1
            path.append(curr)
            path_set.add(curr)
            nxt = parent_of[curr]
            if nxt is not None and nxt in path_set:
                parent_of[curr] = None
                break
            curr = nxt
        for p in path:
            state[p] = 2

    children_by_parent: dict[int, list[int]] = defaultdict(list)
    roots: list[int] = []
    for uid in node_ids:
        p = parent_of[uid]
        if p is None:
            roots.append(uid)
        else:
            children_by_parent[p].append(uid)

    # Iterative post-order traversal (children before parent)
    post_order: list[int] = []
    visited: set[int] = set()
    for root in roots:
        if root in visited:
            continue
        stack: list[tuple[int, bool]] = [(root, False)]
        while stack:
            curr, expanded = stack.pop()
            if expanded:
                post_order.append(curr)
                continue
            if curr in visited:
                continue
            visited.add(curr)
            stack.append((curr, True))
            for child in reversed(children_by_parent.get(curr, ())):
                if child not in visited:
                    stack.append((child, False))

    return parent_of, children_by_parent, post_order


def calculate_coral_period(
    nodes: list[dict[str, Any]],
    *,
    max_payout_pct: Decimal = Decimal("78.00"),
    collect_alerts: bool = True,
    trace_beneficiaries: set[int] | None = None,
) -> dict[str, Any]:
    if not nodes:
        return {
            "results": {},
            "total_lo": 0,
            "total_bonus": Decimal("0.00"),
            "payout_capped": False,
            "payout_scale": Decimal("1.000000"),
            "self_alerts": [],
            "upline_alerts": [],
            "bonus_transfers": [],
        }

    node_map: dict[int, dict[str, Any]] = {}
    node_ids: list[int] = []
    raw_parents: dict[int, int | None] = {}

    for raw in nodes:
        uid = int(raw["user_id"])
        if uid in node_map:
            continue
        ref_raw = raw.get("referrer_id")
        ref_id = int(ref_raw) if ref_raw is not None else None
        lo = max(0, int(raw.get("lo") or 0))
        nso = max(0, int(raw.get("nso") or 0))
        prev_rank = normalize_rank(raw.get("prev_rank"))
        locked_min = normalize_rank(raw.get("locked_min_rank"))
        raw_hist = raw.get("rank_history") or []
        history = [normalize_rank(str(r)) for r in raw_hist if r]
        name_val = (raw.get("name") or "").strip() or f"Пользователь {uid}"

        node_map[uid] = {
            "user_id": uid,
            "referrer_id": ref_id,
            "lo": lo,
            "nso": nso,
            "prev_rank": prev_rank,
            "locked_min_rank": locked_min,
            "rank_history": history,
            "was_director_prev_month": bool(raw.get("was_director_prev_month")),
            "ever_director": bool(raw.get("ever_director")),
            "name": name_val,
        }
        node_ids.append(uid)
        raw_parents[uid] = ref_id

    parent_of, children_by_parent, post_order = _sanitize_forest(node_ids, raw_parents)

    # State computed bottom-up (post-order), with up to 6 stabilization passes
    is_active_director: dict[int, bool] = {uid: False for uid in node_ids}
    lgo_map: dict[int, int] = {uid: 0 for uid in node_ids}
    sgo_map: dict[int, int] = {uid: 0 for uid in node_ids}
    sop_map: dict[int, int] = {uid: 0 for uid in node_ids}
    earned_rank_map: dict[int, str] = {uid: "ASSISTANT" for uid in node_ids}
    new_rank_map: dict[int, str] = {uid: "ASSISTANT" for uid in node_ids}
    new_locked_map: dict[int, str] = {uid: node_map[uid]["locked_min_rank"] for uid in node_ids}
    new_history_map: dict[int, list[str]] = {uid: [] for uid in node_ids}
    is_active_map: dict[int, bool] = {uid: False for uid in node_ids}
    dir_branches_map: dict[int, int] = {uid: 0 for uid in node_ids}
    mast_branches_map: dict[int, int] = {uid: 0 for uid in node_ids}
    comp_dir_children: dict[int, list[int]] = {uid: [] for uid in node_ids}
    non_dir_subtree_lo: dict[int, int] = {uid: 0 for uid in node_ids}
    branch_dir_heads: dict[int, list[int]] = {uid: [] for uid in node_ids}

    for _ in range(6):
        changed = False
        for uid in post_order:
            nd = node_map[uid]
            lo = nd["lo"]
            nso = nd["nso"]
            prev_locked = nd["locked_min_rank"]
            children = children_by_parent.get(uid, [])

            # LGO(u) excludes any active director descendant's subtree
            lgo_val = lo
            comp_heads_for_u: list[int] = []
            for ch in children:
                if is_active_director[ch]:
                    comp_heads_for_u.append(ch)
                else:
                    lgo_val += non_dir_subtree_lo[ch]
                    comp_heads_for_u.extend(branch_dir_heads[ch])
            sgo_val = compute_sgo(lgo_val)

            # Per direct branch metrics
            dir_branches = 0
            mast_branches = 0
            branch_dirs_by_depth: dict[int, list[int]] = {1: [], 2: [], 3: [], 5: [], 6: []}
            branch_sops: list[int] = []
            total_sop = 0
            all_comp_gen1: list[int] = []

            for ch in children:
                ch_heads = [ch] if is_active_director[ch] else branch_dir_heads[ch]
                if not ch_heads:
                    continue
                all_comp_gen1.extend(ch_heads)
                dir_branches += 1
                branch_has_master = False
                b_sop = 0
                b_depth_counts = {1: 0, 2: 0, 3: 0, 5: 0, 6: 0}

                stack_b: list[tuple[int, int]] = [(h, 1) for h in ch_heads]
                seen_b: set[int] = set()
                while stack_b:
                    d_id, gen = stack_b.pop()
                    if d_id in seen_b:
                        continue
                    seen_b.add(d_id)
                    if is_master_rank(new_rank_map[d_id]):
                        branch_has_master = True
                    b_sop += lgo_map[d_id]
                    for depth_key in (1, 2, 3, 5, 6):
                        if gen <= depth_key:
                            b_depth_counts[depth_key] += 1
                    for next_d in comp_dir_children.get(d_id, ()):
                        if next_d not in seen_b:
                            stack_b.append((next_d, gen + 1))

                if branch_has_master:
                    mast_branches += 1
                branch_sops.append(b_sop)
                total_sop += b_sop
                for depth_key in (1, 2, 3, 5, 6):
                    branch_dirs_by_depth[depth_key].append(b_depth_counts[depth_key])

            rule8_exempt = nd["was_director_prev_month"] and any(
                not node_map[d_id]["ever_director"] for d_id in all_comp_gen1
            )

            # Determine earned_rank
            part1_rank = _qualifies_part1_rank(lo, nso)
            earned_rank = part1_rank
            can_be_dir_base = (
                lo >= 70
                and nso >= 3000
                and lo >= RANK_SPECS[prev_locked].min_lo_month
            )
            qualifies_director = False
            if can_be_dir_base:
                for cand_rank in _PART2_RANKS_DESC:
                    spec = RANK_SPECS[cand_rank]
                    if _qualifies_part2_spec(
                        spec,
                        lo=lo,
                        nso=nso,
                        lgo=lgo_val,
                        rule8_exempt=rule8_exempt,
                        dir_branches=dir_branches,
                        mast_branches=mast_branches,
                        branch_dirs_by_depth=branch_dirs_by_depth,
                        branch_sops=branch_sops,
                        total_sop=total_sop,
                    ):
                        earned_rank = cand_rank
                        qualifies_director = True
                        break
                if not qualifies_director:
                    if lgo_val >= 500 or rule8_exempt:
                        earned_rank = "DIRECTOR"
                        qualifies_director = True
                    else:
                        # Fallback to Part 1 STAR_3 (cannot be DIRECTOR without LGO>=500/Rule8/Platinum+)
                        earned_rank = "STAR_3"

            new_hist = (list(nd["rank_history"]) + [earned_rank])[-6:]
            new_locked = compute_locked_min_rank(prev_locked, new_hist)
            new_rank = max_rank(earned_rank, new_locked)
            is_active = lo >= RANK_SPECS[new_rank].min_lo_month
            active_dir = qualifies_director and is_active and is_director_rank(new_rank)

            if (
                active_dir != is_active_director[uid]
                or new_rank != new_rank_map[uid]
                or earned_rank != earned_rank_map[uid]
                or lgo_val != lgo_map[uid]
                or total_sop != sop_map[uid]
            ):
                changed = True

            is_active_director[uid] = active_dir
            lgo_map[uid] = lgo_val
            sgo_map[uid] = sgo_val
            sop_map[uid] = total_sop
            earned_rank_map[uid] = earned_rank
            new_rank_map[uid] = new_rank
            new_locked_map[uid] = new_locked
            new_history_map[uid] = new_hist
            is_active_map[uid] = is_active
            dir_branches_map[uid] = dir_branches
            mast_branches_map[uid] = mast_branches
            comp_dir_children[uid] = all_comp_gen1 if active_dir else []
            non_dir_subtree_lo[uid] = 0 if active_dir else lgo_val
            branch_dir_heads[uid] = [uid] if active_dir else comp_heads_for_u

        if not changed:
            break

    # Bonuses accumulation (Decimal)
    bonus_part1: dict[int, Decimal] = {uid: Decimal("0") for uid in node_ids}
    bonus_super: dict[int, Decimal] = {uid: Decimal("0") for uid in node_ids}
    bonus_generations: dict[int, Decimal] = {uid: Decimal("0") for uid in node_ids}
    bonus_infinity: dict[int, Decimal] = {uid: Decimal("0") for uid in node_ids}

    raw_transfers: list[dict[str, Any]] = []

    # Part 1 stepped differential GO bonus (<= 20% ceiling per coin)
    for uid in node_ids:
        lo_val = node_map[uid]["lo"]
        if lo_val <= 0:
            continue
        lo_dec = Decimal(lo_val)
        paid_pct = Decimal("0")

        if is_active_map[uid]:
            own_pct = min(_PART1_CEILING_PCT, RANK_SPECS[new_rank_map[uid]].discount_lo_pct)
            if own_pct > 0:
                amt = lo_dec * own_pct / _HUNDRED
                bonus_part1[uid] += amt
                if trace_beneficiaries and uid in trace_beneficiaries:
                    raw_transfers.append({
                        "source_user_id": uid,
                        "beneficiary_user_id": uid,
                        "bonus_type": "part1_lo",
                        "generation": 0,
                        "base_amount": lo_dec,
                        "rate_pct": own_pct,
                        "bonus_amount": amt,
                    })
                paid_pct = own_pct

        if paid_pct >= _PART1_CEILING_PCT or is_active_director[uid]:
            continue

        seen_up: set[int] = {uid}
        curr = parent_of[uid]
        up_gen = 1
        while curr is not None and curr not in seen_up and paid_pct < _PART1_CEILING_PCT:
            seen_up.add(curr)
            if is_active_map[curr]:
                anc_pct = min(_PART1_CEILING_PCT, RANK_SPECS[new_rank_map[curr]].discount_lo_pct)
                if anc_pct > paid_pct:
                    diff_pct = anc_pct - paid_pct
                    amt = lo_dec * diff_pct / _HUNDRED
                    bonus_part1[curr] += amt
                    if trace_beneficiaries and curr in trace_beneficiaries:
                        raw_transfers.append({
                            "source_user_id": uid,
                            "beneficiary_user_id": curr,
                            "bonus_type": "part1_go",
                            "generation": up_gen,
                            "base_amount": lo_dec,
                            "rate_pct": diff_pct,
                            "bonus_amount": amt,
                        })
                    paid_pct = anc_pct
            if is_active_director[curr]:
                break
            curr = parent_of[curr]
            up_gen += 1

    # Part 2 bonuses for active directors
    for uid in node_ids:
        if not is_active_director[uid]:
            continue
        nd = node_map[uid]
        spec = RANK_SPECS[new_rank_map[uid]]
        trace_uid = bool(trace_beneficiaries and uid in trace_beneficiaries)

        # Super-Bonus (***)
        if sgo_map[uid] > 0 and spec.super_bonus_pct > 0:
            if nd["was_director_prev_month"] or (
                new_rank_map[uid] in ("DIRECTOR", "SILVER_DIRECTOR") and not nd["ever_director"]
            ):
                sgo_dec = Decimal(sgo_map[uid])
                amt = sgo_dec * spec.super_bonus_pct / _HUNDRED
                bonus_super[uid] = amt
                if trace_uid:
                    raw_transfers.append({
                        "source_user_id": uid,
                        "beneficiary_user_id": uid,
                        "bonus_type": "super",
                        "generation": 0,
                        "base_amount": sgo_dec,
                        "rate_pct": spec.super_bonus_pct,
                        "bonus_amount": amt,
                    })

        # Generations 1..6
        max_gen = len(spec.gen_rates_lgo)
        if max_gen > 0:
            gen_stack: list[tuple[int, int]] = [(d, 1) for d in comp_dir_children[uid]]
            seen_gen: set[int] = set()
            gen_sum = Decimal("0")
            while gen_stack:
                d_id, gen = gen_stack.pop()
                if d_id in seen_gen or gen > max_gen:
                    continue
                seen_gen.add(d_id)
                d_lgo = lgo_map[d_id]
                d_sgo = sgo_map[d_id]
                d_lgo_base = max(0, d_lgo - d_sgo)
                rate_lgo = spec.gen_rates_lgo[gen - 1]
                rate_sgo = spec.gen_rates_sgo[gen - 1]
                amt_base = Decimal(d_lgo_base) * rate_lgo / _HUNDRED
                amt_sgo = Decimal(d_sgo) * rate_sgo / _HUNDRED
                gen_sum += amt_base + amt_sgo
                if trace_uid:
                    if amt_base > 0:
                        raw_transfers.append({
                            "source_user_id": d_id,
                            "beneficiary_user_id": uid,
                            "bonus_type": f"gen_{gen}_lgo",
                            "generation": gen,
                            "base_amount": Decimal(d_lgo_base),
                            "rate_pct": rate_lgo,
                            "bonus_amount": amt_base,
                        })
                    if amt_sgo > 0:
                        raw_transfers.append({
                            "source_user_id": d_id,
                            "beneficiary_user_id": uid,
                            "bonus_type": f"gen_{gen}_sgo",
                            "generation": gen,
                            "base_amount": Decimal(d_sgo),
                            "rate_pct": rate_sgo,
                            "bonus_amount": amt_sgo,
                        })
                if gen < max_gen:
                    for nxt in comp_dir_children.get(d_id, ()):
                        if nxt not in seen_gen:
                            gen_stack.append((nxt, gen + 1))
            bonus_generations[uid] = gen_sum

        # Infinity Bonus 2..inf (****)
        u_inf = spec.infinity_bonus_pct
        if u_inf > 0:
            inf_sum = Decimal("0")
            inf_stack: list[tuple[int, int, Decimal]] = [
                (d, 1, Decimal("0")) for d in comp_dir_children[uid]
            ]
            seen_inf: set[int] = set()
            while inf_stack:
                d_id, gen, max_lower_inf = inf_stack.pop()
                if d_id in seen_inf:
                    continue
                seen_inf.add(d_id)
                d_inf = RANK_SPECS[new_rank_map[d_id]].infinity_bonus_pct
                next_max = max(max_lower_inf, d_inf)
                if gen >= 2:
                    diff_inf = u_inf - next_max
                    if diff_inf > 0:
                        d_lgo_dec = Decimal(lgo_map[d_id])
                        amt = d_lgo_dec * diff_inf / _HUNDRED
                        inf_sum += amt
                        if trace_uid and amt > 0:
                            raw_transfers.append({
                                "source_user_id": d_id,
                                "beneficiary_user_id": uid,
                                "bonus_type": "infinity",
                                "generation": gen,
                                "base_amount": d_lgo_dec,
                                "rate_pct": diff_inf,
                                "bonus_amount": amt,
                            })
                for nxt in comp_dir_children.get(d_id, ()):
                    if nxt not in seen_inf:
                        inf_stack.append((nxt, gen + 1, next_max))
            bonus_infinity[uid] = inf_sum

    # Quantize per-user bonuses
    q_part1: dict[int, Decimal] = {}
    q_super: dict[int, Decimal] = {}
    q_gens: dict[int, Decimal] = {}
    q_inf: dict[int, Decimal] = {}
    q_total: dict[int, Decimal] = {}

    raw_total_bonus = Decimal("0.00")
    total_lo = 0
    for uid in node_ids:
        total_lo += node_map[uid]["lo"]
        if not is_active_map[uid]:
            p1 = sp = gn = inf_b = Decimal("0.00")
        else:
            p1 = _quantize_money(bonus_part1[uid])
            sp = _quantize_money(bonus_super[uid])
            gn = _quantize_money(bonus_generations[uid])
            inf_b = _quantize_money(bonus_infinity[uid])
        tot = p1 + sp + gn + inf_b
        q_part1[uid] = p1
        q_super[uid] = sp
        q_gens[uid] = gn
        q_inf[uid] = inf_b
        q_total[uid] = tot
        raw_total_bonus += tot

    # Payout Guard (default 78.00%)
    max_allowed = Decimal(total_lo) * max_payout_pct / _HUNDRED
    payout_capped = False
    payout_scale = Decimal("1.000000")
    final_total_bonus = raw_total_bonus

    exact_scale = Decimal("1")
    if total_lo > 0 and raw_total_bonus > max_allowed:
        payout_capped = True
        exact_scale = max_allowed / raw_total_bonus
        payout_scale = exact_scale.quantize(_SCALE_QUANT, rounding=ROUND_HALF_UP)
        final_total_bonus = Decimal("0.00")
        for uid in node_ids:
            q_part1[uid] = _quantize_money(q_part1[uid] * exact_scale)
            q_super[uid] = _quantize_money(q_super[uid] * exact_scale)
            q_gens[uid] = _quantize_money(q_gens[uid] * exact_scale)
            q_inf[uid] = _quantize_money(q_inf[uid] * exact_scale)
            q_total[uid] = q_part1[uid] + q_super[uid] + q_gens[uid] + q_inf[uid]
            final_total_bonus += q_total[uid]

    bonus_transfers: list[dict[str, Any]] = []
    if trace_beneficiaries and raw_transfers:
        for tr in raw_transfers:
            b_uid = tr["beneficiary_user_id"]
            if not is_active_map.get(b_uid, False):
                continue
            amt_scaled = _quantize_money(tr["bonus_amount"] * exact_scale)
            bonus_transfers.append({
                "source_user_id": tr["source_user_id"],
                "beneficiary_user_id": b_uid,
                "bonus_type": tr["bonus_type"],
                "generation": tr["generation"],
                "base_amount": _quantize_money(tr["base_amount"]),
                "rate_pct": tr["rate_pct"],
                "bonus_amount": amt_scaled,
            })

    # Build results + notifications
    results: dict[int, dict[str, Any]] = {}
    self_alerts: list[dict[str, Any]] = []
    upline_alerts: list[dict[str, Any]] = []

    for uid in node_ids:
        nd = node_map[uid]
        prev_rank = nd["prev_rank"]
        earned_rank = earned_rank_map[uid]
        new_rank = new_rank_map[uid]
        is_active = is_active_map[uid]
        lo = nd["lo"]
        nso = nd["nso"]
        lgo = lgo_map[uid]
        sgo = sgo_map[uid]
        sop = sop_map[uid]
        dir_branches = dir_branches_map[uid]
        mast_branches = mast_branches_map[uid]

        results[uid] = {
            "user_id": uid,
            "prev_rank": prev_rank,
            "earned_rank": earned_rank,
            "new_rank": new_rank,
            "locked_min_rank": new_locked_map[uid],
            "rank_history": new_history_map[uid],
            "is_active": is_active,
            "is_active_director": is_active_director[uid],
            "lo": lo,
            "nso": nso,
            "lgo": lgo,
            "sgo": sgo,
            "sop": sop,
            "dir_branches": dir_branches,
            "master_branches": mast_branches,
            "next_was_director_prev_month": bool(is_active and is_director_rank(new_rank)),
            "next_ever_director": bool(nd["ever_director"] or (is_active and is_director_rank(new_rank))),
            "bonus_part1": q_part1[uid],
            "bonus_super": q_super[uid],
            "bonus_generations": q_gens[uid],
            "bonus_infinity": q_inf[uid],
            "bonus_total": q_total[uid],
        }

        if not collect_alerts:
            continue

        target_keep_rank = max_rank(prev_rank, new_rank)
        keep_spec = RANK_SPECS[target_keep_rank]
        is_shortfall = (not is_active) or (rank_index(new_rank) < rank_index(prev_rank)) or (
            rank_index(prev_rank) >= 1 and lo < RANK_SPECS[prev_rank].min_lo_month
        )

        if not is_active and RANK_SPECS[new_rank].min_lo_month > 0:
            new_spec = RANK_SPECS[new_rank]
            lo_rem = max(0, new_spec.min_lo_month - lo)
            lgo_rem = max(0, new_spec.min_lgo_month - lgo) if new_spec.min_lgo_month > 0 else 0
            nso_rem = max(0, new_spec.min_nso - nso)
            br_rem = max(0, new_spec.min_director_branches - dir_branches)
            self_alerts.append({
                "user_id": uid,
                "severity": "danger",
                "title": f"Нет активности по рангу {new_rank}",
                "body": (
                    f"Бонус за период не начислен: для активности в ранге {new_rank} "
                    f"не хватает {lo_rem} ЛО (сейчас {lo} из {new_spec.min_lo_month})."
                ),
                "payload": {
                    "type": "inactivity",
                    "rank": new_rank,
                    "lo_remaining": lo_rem,
                    "lgo_remaining": lgo_rem,
                    "nso_remaining": nso_rem,
                    "branches_remaining": br_rem,
                },
            })
        elif rank_index(new_rank) < rank_index(prev_rank):
            prev_spec = RANK_SPECS[prev_rank]
            lo_rem = max(0, prev_spec.min_lo_month - lo)
            lgo_rem = max(0, prev_spec.min_lgo_month - lgo) if prev_spec.min_lgo_month > 0 else 0
            nso_rem = max(0, prev_spec.min_nso - nso)
            br_rem = max(0, prev_spec.min_director_branches - dir_branches)
            self_alerts.append({
                "user_id": uid,
                "severity": "warning",
                "title": f"Снижение ранга с {prev_rank} до {new_rank}",
                "body": (
                    f"Для удержания ранга {prev_rank} не хватило: "
                    f"ЛО={lo_rem}, ЛГО={lgo_rem}, НСО={nso_rem}, веток={br_rem}."
                ),
                "payload": {
                    "type": "downgrade",
                    "prev_rank": prev_rank,
                    "new_rank": new_rank,
                    "lo_remaining": lo_rem,
                    "lgo_remaining": lgo_rem,
                    "nso_remaining": nso_rem,
                    "branches_remaining": br_rem,
                },
            })
        else:
            cur_idx = rank_index(new_rank)
            if cur_idx + 1 < len(RANK_ORDER) and (lo > 0 or nso > 0):
                next_r = RANK_ORDER[cur_idx + 1]
                ns = RANK_SPECS[next_r]
                lo_rem = max(0, ns.min_lo_month - lo)
                lgo_rem = max(0, ns.min_lgo_month - lgo) if ns.min_lgo_month > 0 else 0
                nso_rem = max(0, ns.min_nso - nso)
                br_rem = max(0, ns.min_director_branches - dir_branches)
                close_nso = nso_rem <= max(100, int(ns.min_nso * 0.2))
                close_lo = lo_rem <= max(20, int(ns.min_lo_month * 0.5))
                close_lgo = lgo_rem <= max(100, int(ns.min_lgo_month * 0.3))
                close_br = br_rem <= 1
                if close_nso and close_lo and close_lgo and close_br:
                    self_alerts.append({
                        "user_id": uid,
                        "severity": "info",
                        "title": f"Близко к рангу {next_r}",
                        "body": (
                            f"До следующего ранга {next_r} осталось: "
                            f"ЛО={lo_rem}, ЛГО={lgo_rem}, НСО={nso_rem}, веток={br_rem}."
                        ),
                        "payload": {
                            "type": "close_to_next_rank",
                            "next_rank": next_r,
                            "lo_remaining": lo_rem,
                            "lgo_remaining": lgo_rem,
                            "nso_remaining": nso_rem,
                            "branches_remaining": br_rem,
                        },
                    })

        if is_shortfall and rank_index(target_keep_rank) >= 1:
            lo_rem = max(0, keep_spec.min_lo_month - lo)
            lgo_rem = max(0, keep_spec.min_lgo_month - lgo) if keep_spec.min_lgo_month > 0 else 0
            nso_rem = max(0, keep_spec.min_nso - nso)
            br_rem = max(0, keep_spec.min_director_branches - dir_branches)
            display_name = nd["name"]
            seen_anc: set[int] = {uid}
            anc = parent_of[uid]
            gen = 1
            while anc is not None and anc not in seen_anc and gen <= 6:
                seen_anc.add(anc)
                upline_alerts.append({
                    "user_id": anc,
                    "downline_user_id": uid,
                    "generation": gen,
                    "severity": "warning",
                    "title": f"Неактивный партнёр в {gen}-м поколении: {display_name}",
                    "body": (
                        f"Партнёр {display_name} (ID {uid}, {gen}-е поколение, ранг {target_keep_rank}) "
                        f"не выполнил условия активности: не хватает ЛО={lo_rem}, ЛГО={lgo_rem}, "
                        f"НСО={nso_rem}, веток={br_rem}."
                    ),
                    "payload": {
                        "type": "upline_shortfall",
                        "downline_user_id": uid,
                        "downline_name": display_name,
                        "generation": gen,
                        "target_rank": target_keep_rank,
                        "new_rank": new_rank,
                        "lo_remaining": lo_rem,
                        "lgo_remaining": lgo_rem,
                        "nso_remaining": nso_rem,
                        "branches_remaining": br_rem,
                    },
                })
                anc = parent_of[anc]
                gen += 1

    return {
        "results": results,
        "total_lo": total_lo,
        "total_bonus": final_total_bonus,
        "payout_capped": payout_capped,
        "payout_scale": payout_scale,
        "self_alerts": self_alerts,
        "upline_alerts": upline_alerts,
        "bonus_transfers": bonus_transfers,
    }
