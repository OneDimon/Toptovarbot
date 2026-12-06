import asyncio
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[2]
TGBOT_DIR = ROOT / "tgbot"
if str(TGBOT_DIR) not in sys.path:
    sys.path.insert(0, str(TGBOT_DIR))

from database.base import BaseDatabase  # noqa: E402
from database.general.users import UsersDatabase  # noqa: E402
from database.system.categories_product import CategoriesProductDatabase  # noqa: E402
from database.system.system_info import SystemInfoDatabase  # noqa: E402
from modules.referral_calculation.classes.creater_backup_referral import (  # noqa: E402
    _validate_columns,
    _validate_table,
)


def test_update_rowcount_zero_and_nonzero(monkeypatch):
    cursor = MagicMock()
    cursor.description = None
    cursor.rowcount = 0

    conn = MagicMock()
    conn.cursor.return_value = cursor

    monkeypatch.setattr(BaseDatabase, "connect", staticmethod(lambda: conn))
    db = BaseDatabase()

    res_zero = asyncio.run(db.query_database("UPDATE users SET name = %s WHERE user_id = %s", ("x", 1)))
    assert res_zero == 0

    cursor.rowcount = 1
    res_one = asyncio.run(db.query_database("UPDATE users SET name = %s WHERE user_id = %s", ("x", 1)))
    assert res_one == 1


def test_write_error_propagates_by_default(monkeypatch):
    def broken_connect():
        raise RuntimeError("db down")

    monkeypatch.setattr(BaseDatabase, "connect", staticmethod(broken_connect))
    db = BaseDatabase()

    with pytest.raises(RuntimeError, match="db down"):
        asyncio.run(db.query_database("UPDATE users SET name = %s WHERE user_id = %s", ("x", 1)))


def test_parameterized_queries_reject_sqli_string(monkeypatch):
    executed = []
    cursor = MagicMock()
    cursor.description = [("value",)]
    cursor.fetchall.return_value = []

    def fake_execute(sql_query, params=None):
        executed.append((sql_query, params))

    cursor.execute.side_effect = fake_execute
    conn = MagicMock()
    conn.cursor.return_value = cursor
    monkeypatch.setattr(BaseDatabase, "connect", staticmethod(lambda: conn))

    payload = "x' OR '1'='1"
    asyncio.run(SystemInfoDatabase.get_system_info(payload))
    asyncio.run(CategoriesProductDatabase.get_search_history_user(1, payload))

    assert len(executed) == 2
    for sql_query, params in executed:
        assert payload not in sql_query
        assert payload in params


def test_whitelists_reject_invalid_identifiers():
    with pytest.raises(ValueError):
        asyncio.run(UsersDatabase.set_property(1, "user_id = 999 --", "x"))
    with pytest.raises(ValueError):
        _validate_table("users; DROP TABLE users")
    with pytest.raises(ValueError):
        _validate_columns(["user_id", "evil_col"])
