# Проверка расчёта по МП Coral Club v.11.1

| Файл | Назначение |
|---|---|
| `build_spec.py` → `mp_v11_1_spec.json` | машинно-читаемая копия МП: ранги, условия, ставки, определения, правила, переменные |
| `mp_spec.py` | загрузка спецификации и движка `core.referral.coral_rules` |
| `check_spec_vs_engine.py` | сверка таблицы МП с константами движка (код возврата 1 при расхождении) |
| `mp_probes.py` | сценарии с ожиданием из МП (T*), проверка нереализованных правил (N*), старый калькулятор (L*) |
| `audit_simulation.py` | запуск симулятора с перехватом расчёта по месяцам и пересчётом без закрепления ранга |
| `results/` | вывод проверок и результаты аудита трёх прогонов |

Запуск (из корня репозитория): `python3 qa/mp_compliance/mp_probes.py`, `python3 qa/mp_compliance/audit_simulation.py --topup-lo-prob 0.3 --max-new 9000`.
Расшифровка МП: `docs/marketing_plan/MP_v11_1.md`. Отчёт: `docs/marketing_plan/AUDIT_2026-12-05.md`.
