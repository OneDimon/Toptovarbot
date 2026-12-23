# -*- coding: utf-8 -*-
"""Статическая сверка таблицы МП v.11.1 с константами движка RANK_SPECS. Печатает расхождения."""
import json, sys
from decimal import Decimal as D
from mp_spec import load_spec, load_engine

def main() -> int:
    mp, eng = load_spec(), load_engine()
    diffs, notes = [], []
    for name, m in mp["ranks"].items():
        e = eng.RANK_SPECS[name]
        def chk(field, mp_val, eng_val):
            if mp_val is None:
                return
            if str(mp_val) != str(eng_val):
                diffs.append((name, field, mp_val, eng_val))
        chk("min_nso", m.get("min_nso"), e.min_nso)
        chk("min_lo_month", m.get("min_lo_month"), e.min_lo_month)
        if name in ("DIRECTOR",) or m.get("group"):
            chk("min_lgo_month", m.get("min_lgo_month") or 0, e.min_lgo_month)
        chk("discount_lo_pct", m.get("discount_lo_pct"), int(e.discount_lo_pct))
        if m.get("discount_go_pct_range"):
            chk("discount_go_min", m["discount_go_pct_range"][0], int(e.discount_go_min_pct))
            chk("discount_go_max", m["discount_go_pct_range"][1], int(e.discount_go_max_pct))
        if m.get("group"):
            chk("director_branches", m["director_branches"], e.min_director_branches)
            chk("master_branches", m["master_branches"], e.min_master_branches)
            chk("directors_in_generations", m["directors_in_generations"], e.min_directors_in_gens)
            chk("alt_directors", m["alt_directors"], e.alt_directors_in_gens)
            chk("alt_sop", m["alt_sop"], e.alt_min_sop)
            chk("half_rule", m["requires_half_rule_non_strongest_branches"], e.requires_50_50_rule)
            chk("super_bonus_pct", m["super_bonus_pct_of_sgo"], int(e.super_bonus_pct))
            chk("infinity_bonus_pct", m["infinity_bonus_pct"], int(e.infinity_bonus_pct))
            gl = [int(x) for x in e.gen_rates_lgo]; gs = [int(x) for x in e.gen_rates_sgo]
            ml = [m["generation_bonus_pct"][str(g)]["lgo"] for g in range(1, 7) if str(g) in m["generation_bonus_pct"]]
            ms = [m["generation_bonus_pct"][str(g)]["sgo"] for g in range(1, 7) if str(g) in m["generation_bonus_pct"]]
            if ml != gl: diffs.append((name, "gen_rates_lgo", ml, gl))
            if ms != gs: diffs.append((name, "gen_rates_sgo", ms, gs))
            if m["directors_generation_depth"] is None and e.directors_gen_depth:
                notes.append((name, "глубина поколений не указана на листе МП, в коде", e.directors_gen_depth))
            elif m["directors_generation_depth"] is not None:
                chk("directors_gen_depth", m["directors_generation_depth"], e.directors_gen_depth)
    print(json.dumps({"mismatches": diffs, "assumed_in_code_not_on_sheet": notes}, ensure_ascii=False, indent=1, default=str))
    return 1 if diffs else 0

if __name__ == "__main__":
    sys.exit(main())
