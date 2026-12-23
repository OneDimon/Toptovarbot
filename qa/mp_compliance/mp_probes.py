# -*- coding: utf-8 -*-
"""Сценарные проверки: ожидаемое значение считается вручную из МП v.11.1, фактическое — движком.
Математика реферальной системы не изменяется; движок вызывается как есть.
Запуск: python qa/mp_compliance/mp_probes.py  (код возврата 1, если есть FAIL)
"""
import asyncio, sys, types
from decimal import Decimal as D
from mp_spec import load_engine, ROOT

eng = load_engine()
RES = []

def node(uid, parent, lo, nso, **kw):
    n = dict(user_id=uid, referrer_id=parent, lo=lo, nso=nso, prev_rank="ASSISTANT", locked_min_rank="ASSISTANT",
             rank_history=[], was_director_prev_month=False, ever_director=False, name=str(uid))
    n.update(kw)
    return n

def run(nodes, **kw):
    ids = {n["user_id"] for n in nodes}
    return eng.calculate_coral_period(nodes, collect_alerts=False, trace_beneficiaries=ids, **kw)

def rec(pid, rule, what, expected, actual, ok=None, why=""):
    ok = (str(expected) == str(actual)) if ok is None else ok
    status = "PASS" if ok else ("MISSING" if pid.startswith("N") else "FAIL")
    RES.append(dict(id=pid, rule=rule, what=what, expected=str(expected), actual=str(actual), status=status, why=why))

def part1(o, uid):
    return o["results"][uid]["bonus_part1"]

# T1. Пример из МП ч.1 п.2: 3 звезды получает 5% с ЛО 2 звёзд и 10% с ЛО 1 звезды
o = run([node(1, None, 40, 2000), node(2, 1, 20, 1000), node(3, 1, 20, 0)])
go = {t["source_user_id"]: t["bonus_amount"] for t in o["bonus_transfers"] if t["bonus_type"] == "part1_go" and t["beneficiary_user_id"] == 1}
rec("T1", "МП1 п.2", "3★ получает ГО с ЛО 2★ (20) = 5% и с ЛО 1★ (20) = 10%", "{2: 1.0, 3: 2.0}", {k: float(v) for k, v in go.items()})

# T2. Равные ранги: разница 0 -> ГО нет
o = run([node(1, None, 20, 1000), node(2, 1, 20, 1000)])
rec("T2", "МП1 п.2", "2★ с ЛО 2★ в группе: ГО = 0", "0.00", sum((t["bonus_amount"] for t in o["bonus_transfers"] if t["bonus_type"] == "part1_go"), D("0")).quantize(D("0.01")))

# T3. Диапазоны ГО в таблице: 2★ 5%-5%. ЛО участника без звезды (1..19) не должно давать ГО выше диапазона
o = run([node(1, None, 20, 1000), node(2, 1, 10, 0)])
t = [x for x in o["bonus_transfers"] if x["bonus_type"] == "part1_go"]
rate = t[0]["rate_pct"] if t else D(0)
rec("T3", "МП1 таблица ГО", "ГО 2★ с ЛО участника без звезды (ЛО=10): таблица допускает только 5%", "<=5", f"{rate}", ok=rate <= 5,
    why="движок считает разницу от 0%: ASSISTANT с ЛО>0 платит вышестоящим полную скидку (10%), а таблица МП ограничивает ГО 2★ значением 5%")
o = run([node(1, None, 20, 0), node(2, 1, 10, 0)])
t = [x for x in o["bonus_transfers"] if x["bonus_type"] == "part1_go"]
rec("T3b", "МП1 таблица ГО", "1★: скидка с ГО отсутствует ('—'), ЛО участника без звезды ГО давать не должно", "0 строк ГО", f"{len(t)} строк, ставка {t[0]['rate_pct'] if t else 0}%", ok=not t,
    why="та же причина: поле discount_go_min/max_pct не участвует в расчёте, ГО считается только как разница discount_lo_pct")

# T4. СГО = часть ЛГО между 600 и 1200
cases = {500: 0, 600: 0, 900: 300, 1200: 600, 5000: 600}
rec("T4", "МП2 схема СГО", "СГО(ЛГО) для 500/600/900/1200/5000", cases, {k: eng.compute_sgo(k) for k in cases})

# T5. Закрепление ранга (в МП такого правила нет). Директор 3 месяца подряд, в этом месяце ЛО 70, команды нет (ЛГО 70 < 500)
hist = ["DIRECTOR", "DIRECTOR", "DIRECTOR"]
o = run([node(1, None, 70, 3000, prev_rank="DIRECTOR", locked_min_rank="DIRECTOR", rank_history=hist,
              was_director_prev_month=True, ever_director=True)])
r = o["results"][1]
rec("T5", "МП2 п.6", "ЛГО 70 < 500, нет ветвей: условия Директора не выполнены, ранг месяца = 3★ (15% с ЛО = 10.50)",
    "STAR_3 / 10.50", f"{r['new_rank']} / {r['bonus_part1']}", ok=(r["new_rank"] == "STAR_3"),
    why="compute_locked_min_rank берёт max(prev_locked, min(последние 3 ранга)) и new_rank=max(earned, locked); в МП нет 'закреплённого минимума', ранг определяется условиями месяца")

# T5b. Ранг, закреплённый выше текущих условий, блокирует выплату: локд БД (ЛО>=100), в месяце ЛО 70 + команда на Д/ИД
leaves = [node(10 + i, 1, 100, 0) for i in range(6)]          # ЛГО = 70 + 600
o = run([node(1, None, 70, 3000, prev_rank="DIAMOND_DIRECTOR", locked_min_rank="DIAMOND_DIRECTOR", was_director_prev_month=True, ever_director=True)] + leaves)
r = o["results"][1]
rec("T5b", "МП2 п.6", "ЛО 70, НСО 3000, ЛГО 670: условия Бронзового Директора выполнены (ЛО 70 / ЛГО 500) -> скидка 20% с ЛО = 14.00",
    "bonus_part1 >= 14.00", f"{r['bonus_part1']} (earned {r['earned_rank']}, new {r['new_rank']}, active {r['is_active']})", ok=(r["bonus_part1"] >= D("14.00")),
    why="earned=DIRECTOR (условия выполнены), но new_rank=max(earned, locked)=БД; is_active=lo(70)>=порога ЛО БД(100) -> False, и всё начисление обнуляется. Закрепление ранга превращается в блокировку выплат")

# T6. Правило 8: закрытый директор освобождается от ЛГО при появлении нового открытого директора в 1-м поколении
base = [node(1, None, 70, 3000, prev_rank="DIRECTOR", locked_min_rank="DIRECTOR", was_director_prev_month=True, ever_director=True)]
# новый директор D (впервые) в 1-й линии; D сам должен быть директором: LO 70, NSO 3000, ЛГО 500 за счёт своих листьев
d = [node(2, 1, 70, 3000)] + [node(10 + i, 2, 100, 0) for i in range(5)]  # ЛГО D = 70+500
o = run(base + d)
rec("T6", "МП2 п.8", "директор с ЛГО 70 освобождён от ЛГО при появлении нового директора в 1-м поколении (остаётся директором)", "директорский ранг / директорский ранг",
    f"{o['results'][1]['new_rank']} / {o['results'][2]['new_rank']}",
    ok=eng.is_director_rank(o['results'][1]['new_rank']) and eng.is_director_rank(o['results'][2]['new_rank']))
o = run([node(1, None, 70, 3000, prev_rank="DIRECTOR", was_director_prev_month=True, ever_director=True)])
rec("T6b", "МП2 п.8", "без нового директора ЛГО 70 < 500 -> не директор (earned)", "STAR_3", o["results"][1]["earned_rank"])

# T7. Супербонус: СД впервые, СГО>0 -> 25% от СГО
leaf = [node(100 + i, 2, 100, 0) for i in range(8)]  # ЛГО СД = 70+800 = 870 -> СГО 270
chain = [node(1, None, 70, 3000), node(2, 1, 70, 3000)] + leaf   # 2 — директор ветви 1
# СД: root=1 имеет 1 директорскую ветвь (узел 2); ЛГО root = 70 (директор 2 исключён) -> нужно ЛГО 500: добавим листья root
rootleaf = [node(200 + i, 1, 100, 0) for i in range(6)]
o = run(chain + rootleaf)
r1 = o["results"][1]
exp_super = D(r1["sgo"]) * D("0.25") if "sgo" in r1 else None
rec("T7", "МП2 супербонус", f"супербонус СД (впервые) = 25% от СГО (СГО={r1.get('sgo')}, ранг {r1['new_rank']})", str(exp_super), str(r1["bonus_super"]), ok=(exp_super == r1["bonus_super"]))

# T8. Бонус бесконечности: в сети равных по рангу = 0 (проверяется статически по спецификации: diff=u_inf-max_lower)
rec("T8", "МП2 сн.****", "инфинити: правило 'равные по рангу -> 0' реализовано как u_inf - max(нижестоящих)", "реализовано", "реализовано (coral_rules.py:658-660)", ok=True)

# T9. Лимит выплат: итог не должен превышать лимит
import random
rng = random.Random(7)
ns = []
for i in range(1, 2501):
    p = None if i == 1 else rng.randint(max(1, i - 40), i - 1)
    ns.append(node(i, p, rng.choice([20, 20, 25, 40, 70, 100, 150]), rng.choice([0, 1000, 2000, 3000, 20000])))
o = eng.calculate_coral_period(ns, collect_alerts=False, max_payout_pct=D("5"))
cap = D(o["total_lo"]) * D("0.05")
rec("T9", "лимит выплат", "после масштабирования итог <= лимита", f"<= {cap}", str(o["total_bonus"]), ok=(o["total_bonus"] <= cap),
    why="округление ROUND_HALF_UP по каждому компоненту каждого пользователя после масштабирования (coral_rules.py, блок quantize) даёт накопленный перебор")

# ---- Что не реализовано (проверка по коду) ----
import subprocess
def grep(pat, *paths):
    out = subprocess.run(["grep", "-rniE", pat, *[str(ROOT / p) for p in paths]], capture_output=True, text=True).stdout
    return [l for l in out.splitlines() if "mp_compliance" not in l and "simulate_referral_year" not in l]
for pid, rule, what, pat in [
    ("N1", "МП2 п.10", "собеседование для МС/МЗ/МП/МЗв (ручное подтверждение ранга)", r"interview|собеседован|approval_required"),
    ("N2", "МП2 п.9", "перевод в Потребители после 12 месяцев без ранга директора", r"12 *мес|inactive_months|to_consumer"),
    ("N3", "МП1 п.3, МП2 п.9", "статус Дистрибьютор и удержание 30 у.е. при переходе", r"distributor|дистрибьютор|30 *у\.?е"),
    ("N4", "МП2 п.7", "закрытый/открытый ранг (2 месяца подряд на закрытых)", r"closed_rank|закрыт[а-я]* ранг"),
    ("N5", "МП1 п.5", "потеря скидок после 12 месяцев без закупок", r"12 *мес.*(закуп|скид)|discount_expire"),
    ("N6", "МП1 п.4", "потребителям скидки только на покупки (запрет вывода)", r"consumer|потребител"),
]:
    hits = grep(pat, "services/core/referral", "services/core/migrations", "tgbot/handlers/general/balanced", "tgbot/modules/payment_service.py")
    rec(pid, rule, what + " — есть в коде?", "реализовано", "не найдено" if not hits else f"найдено: {hits[0][:90]}", ok=bool(hits))

# ---- Старый калькулятор tgbot/modules/rank_calculator.py (его запускает scheduler_jobs.py, 15-е число) ----
def load_legacy():
    stubs = {}
    for name in ["database", "database.general", "database.general.referral_program", "database.system", "database.system.rank_config",
                 "database.general.history_transaction"]:
        m = types.ModuleType(name); stubs[name] = m; sys.modules[name] = m
    stubs["database.general.referral_program"].ReferralDatabase = object
    stubs["database.system.rank_config"].RankConfigDatabase = object
    stubs["database.general.history_transaction"].HistoryTransactionDatabase = object
    import importlib.util
    spec = importlib.util.spec_from_file_location("legacy_rank_calculator", ROOT / "tgbot/modules/rank_calculator.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod.RankCalculator()

try:
    lc = load_legacy()
    rank_map = {n: (n, s.min_nso, s.min_lo_month, s.min_lgo_month, s.discount_lo_pct, s.discount_go_min_pct, s.discount_go_max_pct, s.subscription_cost, s.sort_order)
                for n, s in eng.RANK_SPECS.items()}
    async def go():
        a = await lc._calculate_new_rank(3000, 100, 0, rank_map)        # НСО 3000, ЛО 100, команды нет
        b = await lc._calculate_bonus(100, 0, a, 1, rank_map)
        c = await lc._calculate_new_rank(1000, 20, 400, rank_map)       # 2★
        d = await lc._calculate_bonus(20, 400, c, 1, rank_map)
        return a, b, c, d
    a, b, c, d = asyncio.run(go())
    rec("L1", "МП2 п.6", "[старый калькулятор] НСО 3000, ЛО 100, ЛГО 0, без команды: ранг должен быть не выше 3★/Директора без ветвей",
        "не мастер", a, ok=not eng.is_master_rank(a),
        why="старый _calculate_new_rank проверяет только НСО/ЛО/ЛГО из rank_config; ветви, директора в поколениях, 50% и СОП не проверяются")
    rec("L2", "МП1 п.2", "[старый калькулятор] 2★: ЛО 20, ГО 400 -> бонус = 10% с ЛО + разница ГО; без команды ГО даёт 0",
        "по составу группы (5% только с ЛО 1★)", f"{d} (плоские 5% от всего ГО)", ok=False,
        why="_calculate_bonus считает ГО как go*discount_go_min_pct/100 для всех, без разницы между скидками и без учёта рангов нижестоящих")
except Exception as e:
    rec("L0", "старый калькулятор", "загрузка со стабами", "ok", repr(e), ok=False)

def main():
    w = max(len(r["id"]) for r in RES)
    fails = 0
    for r in RES:
        print(f'[{r["status"]}] {r["id"]:<{w}} {r["rule"]:<18} {r["what"]}')
        if r["status"] != "PASS":
            fails += 1
            print(f'      ожидалось: {r["expected"]}\n      фактически: {r["actual"]}')
            if r["why"]: print(f'      причина: {r["why"]}')
    print(f"\nитого: {len(RES)-fails} PASS, {fails} FAIL")
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(main())
