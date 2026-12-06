import asyncio
import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[2]
TGBOT_DIR = ROOT / "tgbot"
if str(TGBOT_DIR) not in sys.path:
    sys.path.insert(0, str(TGBOT_DIR))

from database.base import BaseDatabase  # noqa: E402
from modules.scheduler_jobs import run_with_advisory_lock  # noqa: E402


def test_advisory_lock_prevents_duplicate_execution(monkeypatch):
    state = {"locked": False, "runs": 0}

    def fake_connect():
        conn = MagicMock()
        cur = MagicMock()

        def fake_execute(sql_query, params=None):
            if "pg_try_advisory_lock" in sql_query:
                if state["locked"]:
                    cur.fetchone.return_value = (False,)
                else:
                    state["locked"] = True
                    cur.fetchone.return_value = (True,)
            elif "pg_advisory_unlock" in sql_query:
                state["locked"] = False

        cur.execute.side_effect = fake_execute
        conn.cursor.return_value = cur
        return conn

    monkeypatch.setattr(BaseDatabase, "connect", staticmethod(fake_connect))

    async def job():
        state["runs"] += 1
        await asyncio.sleep(0.05)

    async def run_both():
        return await asyncio.gather(
            run_with_advisory_lock(900004, job),
            run_with_advisory_lock(900004, job),
        )

    r1, r2 = asyncio.run(run_both())
    assert {r1, r2} == {True, False}
    assert state["runs"] == 1
