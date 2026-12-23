# -*- coding: utf-8 -*-
"""Загрузка МП v.11.1 и подключение движка core.referral.coral_rules без установки пакета."""
import importlib.util, json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent

def load_spec() -> dict:
    return json.loads((HERE / "mp_v11_1_spec.json").read_text(encoding="utf-8"))

def load_engine():
    p = ROOT / "services" / "core" / "referral" / "coral_rules.py"
    spec = importlib.util.spec_from_file_location("coral_rules", p)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["coral_rules"] = mod
    spec.loader.exec_module(mod)
    return mod
