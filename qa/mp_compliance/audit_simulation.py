# -*- coding: utf-8 -*-
"""Аудит симуляции по МП v.11.1. Симулятор qa/simulate_referral_year.py и движок не изменяются:
вызов calculate_coral_period оборачивается, входы и результаты каждого месяца разбираются по правилам МП,
затем те же входы пересчитываются движком без закрепления ранга (locked_min_rank/rank_history сброшены).
Запуск: python qa/mp_compliance/audit_simulation.py --topup-lo-prob 0.3 --out /tmp/audit.json
"""
import argparse, importlib.util, json, sys, time
from collections import Counter
from decimal import Decimal as D
from mp_spec import load_spec, load_engine, ROOT

MP = load_spec()
eng = load_engine()

def load_sim():
    spec = importlib.util.spec_from_file_location("sim", ROOT / "qa" / "simulate_referral_year.py")
    m = importlib.util.module_from_spec(spec); sys.modules["sim"] = m; spec.loader.exec_module(m)
    return m

def audit_month(nodes, out, month_idx, stats):
    res = out["results"]; N = len(res)
    tot_lo = out["total_lo"]; tot = out["total_bonus"]
    row = {"month": month_idx, "users": N, "total_lo": tot_lo, "total_bonus": str(tot),
           "payout_pct": float(tot / D(tot_lo) * 100) if tot_lo else 0.0}
    # 1. ранг движка против условий МП
    lock_up = 0; lock_bonus_users = 0; viol = Counter(); senior = Counter(); assistant_lo = 0; assistant_lo_users = 0
    for u, r in res.items():
        new, earned = r["new_rank"], r["earned_rank"]
        if eng.rank_index(new) > eng.rank_index(earned):
            lock_up += 1
            if r["is_active"] and r["bonus_total"] > 0: lock_bonus_users += 1
        m = MP["ranks"].get(new)
        if m and m.get("group") and r["is_active"]:
            if r["lgo"] < (m.get("min_lgo_month") or 0): viol[(new, "ЛГО ниже порога ранга")] += 1
            if r["dir_branches"] < m["director_branches"]: viol[(new, "ветвей директоров меньше")] += 1
            if r["master_branches"] < m["master_branches"]: viol[(new, "мастерских ветвей меньше")] += 1
        if m and m.get("group") == "senior" and r["is_active"]: senior[new] += 1
        if new == "ASSISTANT" and 0 < r["lo"] < 20:
            assistant_lo += r["lo"]; assistant_lo_users += 1
    row.update(rank_above_earned=lock_up, rank_above_earned_and_paid=lock_bonus_users,
               senior_group_active={k: v for k, v in senior.items()},
               mp_condition_violations_for_new_rank={f"{a}: {b}": c for (a, b), c in viol.items()},
               assistant_lo_1_19_users=assistant_lo_users, assistant_lo_1_19_points=assistant_lo)
    # 2. что-если: те же входы, без закрепления ранга
    nl = [dict(n, locked_min_rank="ASSISTANT", rank_history=[]) for n in nodes]
    alt = eng.calculate_coral_period(nl, collect_alerts=False)
    row["whatif_no_lock_total_bonus"] = str(alt["total_bonus"])
    row["lock_extra_bonus"] = str(tot - alt["total_bonus"])
    row["lock_extra_pct_of_bonus"] = float((tot - alt["total_bonus"]) / tot * 100) if tot else 0.0
    row["whatif_rank_changes"] = sum(1 for u in res if alt["results"][u]["new_rank"] != res[u]["new_rank"])
    # 3. предел
    row["cap_overshoot"] = str(max(D(0), tot - D(tot_lo) * D("0.78"))) if out["payout_capped"] else "не сработал"
    stats.append(row)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--topup-lo-prob", type=float, default=0.0)
    ap.add_argument("--months", type=int, default=12); ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--min-new", type=int, default=1000); ap.add_argument("--max-new", type=int, default=18000)
    ap.add_argument("--out", default="/tmp/audit.json"); a = ap.parse_args()
    sim = load_sim(); real = sim.calculate_coral_period; stats = []; cnt = {"i": 0}
    def wrapper(nodes, **kw):
        out = real(nodes, **kw); cnt["i"] += 1
        audit_month(nodes, out, cnt["i"], stats); return out
    sim.calculate_coral_period = wrapper
    argv = ["sim", "--topup-lo-prob", str(a.topup_lo_prob), "--months", str(a.months), "--seed", str(a.seed),
            "--min-new", str(a.min_new), "--max-new", str(a.max_new), "--out-dir", "/tmp/audit_sim_out"]
    sys.argv = argv; t = time.time(); sim.main()
    json.dump(stats, open(a.out, "w"), ensure_ascii=False, indent=1)
    print("done", round(time.time() - t), "s; months:", len(stats))

if __name__ == "__main__":
    main()
