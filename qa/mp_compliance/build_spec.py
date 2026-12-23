# -*- coding: utf-8 -*-
"""Генерирует mp_v11_1_spec.json — машинно-читаемая копия МП Coral Club v.11.1 (01.07.2012).
Источник: docs/marketing_plan/MP_v11_1_part1_discount.jpg и MP_v11_1_part2_directors.jpg.
Значения, которые на листе читаются неоднозначно, помечены в поле "confidence" и перечислены в "open_questions".
"""
import json, pathlib

RANKS = ["STAR_1","STAR_2","STAR_3","DIRECTOR","SILVER_DIRECTOR","GOLD_DIRECTOR","EMERALD_DIRECTOR",
         "DIAMOND_DIRECTOR","DIAMOND_PLUS","BRONZE_MASTER","SILVER_MASTER","GOLD_MASTER","PLATINUM_MASTER","STAR_MASTER"]
TITLES = {"STAR_1":("1 звезда",None),"STAR_2":("2 звезды",None),"STAR_3":("3 звезды",None),
 "DIRECTOR":("Бронзовый Директор","Д"),"SILVER_DIRECTOR":("Серебряный Директор","СД"),
 "GOLD_DIRECTOR":("Золотой Директор","ЗД"),"EMERALD_DIRECTOR":("Изумрудный Директор","ИД"),
 "DIAMOND_DIRECTOR":("Бриллиантовый Директор","БД"),"DIAMOND_PLUS":("Бриллиантовый Директор +","БД+"),
 "BRONZE_MASTER":("Бронзовый Мастер","М"),"SILVER_MASTER":("Серебряный Мастер","МС"),
 "GOLD_MASTER":("Золотой Мастер","МЗ"),"PLATINUM_MASTER":("Платиновый Мастер","МП"),"STAR_MASTER":("Звёздный Мастер","МЗв")}
GROUP = {"DIRECTOR":"junior","SILVER_DIRECTOR":"junior","GOLD_DIRECTOR":"junior","EMERALD_DIRECTOR":"junior",
         "DIAMOND_DIRECTOR":"middle","DIAMOND_PLUS":"middle","BRONZE_MASTER":"middle",
         "SILVER_MASTER":"senior","GOLD_MASTER":"senior","PLATINUM_MASTER":"senior","STAR_MASTER":"senior"}
# --- Часть 2 (директорская программа), порядок: Д, СД, ЗД, ИД, БД, БД+, М, МС, МЗ, МП, МЗв
D = RANKS[3:]
dir_branches   = [0,1,2,3,4,4,5,5,7,7,10]
mast_branches  = [0,0,0,0,0,0,0,1,3,6,10]
dirs_in_gens   = [0,1,3,6,12,18,24,36,0,0,0]
gens_depth     = [None,None,None,None,5,5,6,6,None,None,None]   # на листе указана только для БД и выше
alt_dirs       = [0,0,2,4,8,12,16,24,0,0,0]
alt_sop        = [0,0,2400,4800,9600,14400,19200,28800,0,0,0]
req_5050       = [False]*4+[True]*4+[False]*3                      # знак * в БД, БД+, М, МС
min_lo = [70,70,70,70,100,100,100,100,100,100,100]
min_lgo= [500,500,500,500,500,500,500,500,500,None,None]          # "100/–" только у МП и МЗв
super_bonus=[25,25,20,20,20,20,20,20,20,20,20]
gen_lgo = {1:[None,9,9,9,9,10,11,12,13,14,15],2:[None,7,7,7,7,7,7,7,7,7,7],3:[None,None,5,5,5,5,5,5,5,5,5],
           4:[None,None,None,5,5,5,5,5,5,5,5],5:[None,None,None,None,5,5,5,5,5,5,5],6:[None,None,None,None,None,None,4,4,4,4,4]}
gen_sgo = {1:[None,9,9,9,9,10,11,12,13,14,15],2:[None,5,5,5,5,5,5,5,5,5,5],3:[None,None,3,3,3,3,3,3,3,3,3],
           4:[None,None,None,3,3,3,3,3,3,3,3],5:[None,None,None,None,3,3,3,3,3,3,3],6:[None,None,None,None,None,None,2,2,2,2,2]}
infinity=[0,0,0,0,1,2,3,4,5,6,7]
ranks={}
for r,(t,ab) in TITLES.items(): ranks[r]={"title":t,"abbr":ab}
for r,i in ((r,i) for i,r in enumerate(D)):
    ranks[r].update({"group":GROUP[r],"min_nso":3000,"min_lo_month":min_lo[i],"min_lgo_month":min_lgo[i],
      "director_branches":dir_branches[i],"master_branches":mast_branches[i],
      "directors_in_generations":dirs_in_gens[i],"directors_generation_depth":gens_depth[i],
      "alt_directors":alt_dirs[i],"alt_sop":alt_sop[i],"requires_half_rule_non_strongest_branches":req_5050[i],
      "bonus_lo_go":"20% / 5%-15%","discount_lo_pct":20,"discount_go_pct_range":[5,15],
      "super_bonus_pct_of_sgo":super_bonus[i],
      "generation_bonus_pct":{str(g):{"lgo":gen_lgo[g][i],"sgo":gen_sgo[g][i]} for g in range(1,7) if gen_lgo[g][i] is not None},
      "infinity_bonus_pct":infinity[i],
      "needs_president_interview":GROUP[r]=="senior"})
# --- Часть 1 (дисконтная программа) — читается частично, см. confidence
ranks["STAR_1"].update({"min_nso":None,"min_lo_month":20,"discount_lo_pct":5,"discount_go_pct_range":None})
ranks["STAR_2"].update({"min_nso":1000,"min_lo_month":20,"discount_lo_pct":10,"discount_go_pct_range":[5,5]})
ranks["STAR_3"].update({"min_nso":2000,"min_lo_month":40,"discount_lo_pct":15,"discount_go_pct_range":[5,10]})
ranks["DIRECTOR"].update({"min_nso":3000,"min_lo_month":70,"min_lgo_month":500})
spec={
 "name":"Coral Club МП v.11.1","date":"2012-07-01",
 "sources":["docs/marketing_plan/MP_v11_1_part1_discount.jpg","docs/marketing_plan/MP_v11_1_part2_directors.jpg"],
 "confidence":{"part2":"высокая (лист 900x630 читается полностью)","part1":"средняя (лист 320x224, таблица и правила 1-5 прочитаны с увеличением, часть сносок не читается)"},
 "units":"баллы; перевод баллов в деньги/коины определяется компанией и в МП не задан",
 "definitions":{
  "ЛО":"личный объём — персональные покупки члена клуба за месяц, в баллах",
  "СО":"сетевой объём — своё ЛО плюс ЛО всех членов нисходящей сети независимо от статуса, ранга и уровня",
  "НСО":"накопительный СО — накопленный СО с момента вступления в клуб",
  "ГО":"групповой объём — сумма ЛО членов клуба вашей сети (формулировка читается частично)",
  "ЛГО":"личный групповой объём = ЛО + ГО; ЛГО нижестоящих директоров не входит в ЛГО вышестоящего директора",
  "СОП":"суммарный объём поколений директоров — сумма ЛГО поколений директоров",
  "СГО":"часть ЛГО свыше 600 баллов, но не выше 1200; максимум 600; если ЛГО <= 600, СГО = 0 (СГО = clamp(ЛГО,600,1200)-600)"},
 "statuses":{"max_consumer_rank":"STAR_3","consumer":"Потребитель (1-3 звезды)","distributor":"Дистрибьютор (нужен для звания Директор)"},
 "ranks":ranks,
 "variables":{
  "part1_rank_thresholds":{"STAR_2":{"nso":1000,"lo":20},"STAR_3":{"nso":2000,"lo":40},"DIRECTOR":{"nso":3000,"lo":70,"lgo":500}},
  "sgo_zone_bounds":[600,1200],"sgo_max":600,
  "director_distributor_fee_cu":30,
  "inactivity_months_discount_loss":12,
  "inactivity_months_director_to_consumer":12,
  "rank_confirmation_months":2,
  "super_bonus_pct":{"junior_first_two":25,"from_gold_director":20}},
 "rules":[
  {"id":"P1-1","text":"1 звезда: покупка дисконтной карты; клубные цены и накопительная скидка 5% с ЛО за собственные покупки."},
  {"id":"P1-2","text":"2 и 3 звезды: НСО 1000/2000 и ЛО 20/40. Скидки с ГО = разница между скидками на ЛО потребителей. Пример: 3 звезды получает 5% с ЛО 2 звёзд и 10% с ЛО 1 звезды."},
  {"id":"P1-3","text":"Для звания Директор необходимо перейти в статус Дистрибьютор, НСО 3000, ЛО 70, ЛГО 500 за месяц; за переход удерживается 30 у.е. из бонусов (читается частично)."},
  {"id":"P1-4","text":"Потребители (1-3 звезды) используют накопленные скидки только на покупку продукции компании."},
  {"id":"P1-5","text":"Дисконтная карта без срока действия; 12 месяцев без закупок -> на 13 месяц теряются все скидки (читается частично)."},
  {"id":"P1-fn","text":"Начисление скидок производится с 1-го числа следующего месяца (сноска **, читается частично)."},
  {"id":"P2-6","text":"Ранги директоров зависят от ЛО, ЛГО, количества директорских и мастерских ветвей, общего количества директоров в определённых поколениях."},
  {"id":"P2-7","text":"Для дипломов и значков ранг нужно закрыть: 2 месяца подряд выполнять условия ранга только на закрытых директорах и мастерах, иначе ранг открытый."},
  {"id":"P2-8","text":"Любой закрытый директор при появлении нового открытого директора в 1-м поколении освобождается от требования к ЛГО."},
  {"id":"P2-9","text":"Дистрибьютор, не поддерживающий ранг директора 12 месяцев подряд, переводится в Потребители; при повторном переходе повторно удерживается 30 у.е. из бонусов."},
  {"id":"P2-10","text":"Для открытия рангов Старшей группы (МС, МЗ, МП, МЗв) нужно собеседование у Президента (Вице-президента) компании."},
  {"id":"P2-fn1","text":"* Директоров и СОП во всех ветвях, кроме сильной, должно быть не менее половины требуемого."},
  {"id":"P2-fn2","text":"** Директорская ветвь с любым количеством мастеров считается одной мастерской ветвью."},
  {"id":"P2-fn3","text":"*** Супербонус получают только директора, подтвердившие ранг в предыдущем месяце; требование не относится к Д и СД, открывшим ранг впервые (на листе «Д и ЛД» — по смыслу СД)."},
  {"id":"P2-fn4","text":"**** Бонус бесконечности уменьшается на бонус бесконечности нижестоящих директоров; в сети равных по рангу он равен нулю."}],
 "open_questions":[
  "Глубина поколений для СД/ЗД/ИД на листе не указана (в коде 1/2/3).",
  "Чему равен 'закрытый' директор и как он учитывается в счёте директоров.",
  "Основа бонуса бесконечности (ЛГО или иная).",
  "Часть 1: сноски **, формулировка ГО, условия 30 у.е. читаются с трудом — нужен лист в большем разрешении."]
}
out=pathlib.Path(__file__).with_name("mp_v11_1_spec.json")
out.write_text(json.dumps(spec,ensure_ascii=False,indent=2),encoding="utf-8")
print("written",out,len(out.read_text()))
