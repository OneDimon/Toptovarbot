import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx

ROOT = Path(__file__).resolve().parents[2]
TGBOT_DIR = ROOT / "tgbot"
if str(TGBOT_DIR) not in sys.path:
    sys.path.insert(0, str(TGBOT_DIR))

from handlers.loader.delivery_order.main_class import (  # noqa: E402
    show_open_orders,
    take_order,
)


def _http_error(status_code: int, code: str) -> httpx.HTTPStatusError:
    req = httpx.Request("GET", "http://127.0.0.1:8100/test")
    resp = httpx.Response(status_code, json={"error": {"code": code}}, request=req)
    return httpx.HTTPStatusError("err", request=req, response=resp)


def test_bot_show_open_orders_subscription_denied(monkeypatch):
    client_mock = MagicMock()
    client_mock.list_loader_open_deliveries = AsyncMock(side_effect=_http_error(403, "subscription_required"))
    monkeypatch.setattr("handlers.loader.delivery_order.main_class.CoreClient", lambda: client_mock)

    call = MagicMock()
    call.from_user.id = 997100
    call.message.answer = AsyncMock()
    call.answer = AsyncMock()

    asyncio.run(show_open_orders(call))
    call.message.answer.assert_awaited_once()
    assert "Доступ закрыт" in call.message.answer.call_args[0][0]


def test_bot_take_order_conflict(monkeypatch):
    client_mock = MagicMock()
    client_mock.take_delivery = AsyncMock(side_effect=_http_error(409, "delivery_not_available"))
    monkeypatch.setattr("handlers.loader.delivery_order.main_class.CoreClient", lambda: client_mock)

    call = MagicMock()
    call.from_user.id = 997100
    call.data = "delivery_take_42"
    call.message.message_id = 777
    call.answer = AsyncMock()

    asyncio.run(take_order(call, MagicMock()))
    call.answer.assert_awaited_once()
    assert call.answer.call_args[1]["show_alert"] is True
