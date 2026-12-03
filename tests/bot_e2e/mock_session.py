from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Optional, Type

from aiogram import Bot, types
from aiogram.client.session.base import BaseSession
from aiogram.methods.base import Response, TelegramMethod, TelegramType


@dataclass
class RecordedButton:
    text: str
    callback_data: Optional[str] = None
    url: Optional[str] = None
    request_contact: bool = False


@dataclass
class RecordedCall:
    method_name: str
    chat_id: Optional[int | str] = None
    text: Optional[str] = None
    caption: Optional[str] = None
    buttons: list[list[RecordedButton]] = field(default_factory=list)
    raw_method: Any = None
    message_id: Optional[int] = None
    callback_query_id: Optional[str] = None
    show_alert: Optional[bool] = None

    @property
    def display_text(self) -> str:
        return self.text or self.caption or ""

    def flat_buttons(self) -> list[RecordedButton]:
        return [btn for row in self.buttons for btn in row]


def _extract_buttons(reply_markup: Any) -> list[list[RecordedButton]]:
    if reply_markup is None:
        return []
    rows: list[list[RecordedButton]] = []
    if isinstance(reply_markup, types.InlineKeyboardMarkup):
        for row in reply_markup.inline_keyboard:
            rows.append([
                RecordedButton(
                    text=btn.text,
                    callback_data=btn.callback_data,
                    url=btn.url,
                )
                for btn in row
            ])
    elif isinstance(reply_markup, types.ReplyKeyboardMarkup):
        for row in reply_markup.keyboard:
            rows.append([
                RecordedButton(
                    text=btn.text,
                    request_contact=bool(btn.request_contact),
                )
                for btn in row
            ])
    return rows


class MockBotSession(BaseSession):
    """In-memory aiogram BaseSession that records all outgoing Bot API calls without network I/O."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[RecordedCall] = []
        self._next_message_id: int = 1000

    def clear(self) -> None:
        self.calls.clear()

    def messages(self) -> list[RecordedCall]:
        return [
            c for c in self.calls
            if c.method_name in ("sendMessage", "editMessageText", "sendPhoto", "sendDocument")
        ]

    def last_message(self) -> Optional[RecordedCall]:
        msgs = self.messages()
        return msgs[-1] if msgs else None

    def all_texts(self) -> list[str]:
        return [c.display_text for c in self.messages() if c.display_text]

    async def close(self) -> None:
        return None

    async def make_request(
        self,
        bot: Bot,
        method: TelegramMethod[TelegramType],
        timeout: Optional[int] = None,
    ) -> TelegramType:
        method_name = getattr(method, "__api_method__", type(method).__name__)
        chat_id = getattr(method, "chat_id", None)
        text = getattr(method, "text", None)
        caption = getattr(method, "caption", None)
        reply_markup = getattr(method, "reply_markup", None)
        buttons = _extract_buttons(reply_markup)
        msg_id = getattr(method, "message_id", None)

        if method_name in ("sendMessage", "sendPhoto", "sendDocument"):
            self._next_message_id += 1
            msg_id = self._next_message_id

        recorded = RecordedCall(
            method_name=method_name,
            chat_id=chat_id,
            text=text,
            caption=caption,
            buttons=buttons,
            raw_method=method,
            message_id=msg_id,
            callback_query_id=getattr(method, "callback_query_id", None),
            show_alert=getattr(method, "show_alert", None),
        )
        self.calls.append(recorded)

        if method_name in ("sendMessage", "editMessageText", "sendPhoto", "sendDocument"):
            numeric_chat_id = int(chat_id) if isinstance(chat_id, (int, str)) and str(chat_id).lstrip("-").isdigit() else 0
            return types.Message(
                message_id=msg_id or self._next_message_id,
                date=datetime.now(timezone.utc),
                chat=types.Chat(id=numeric_chat_id, type="private"),
                from_user=types.User(id=bot.id, is_bot=True, first_name="TestBot", username="test_bot"),
                text=text,
                caption=caption,
            )  # type: ignore[return-value]

        if method_name == "getMe":
            return types.User(
                id=bot.id,
                is_bot=True,
                first_name="TestBot",
                username="test_bot",
            )  # type: ignore[return-value]

        return True  # type: ignore[return-value]

    async def stream_content(
        self,
        url: str,
        headers: Optional[dict[str, Any]] = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes, None]:
        if False:
            yield b""
        return
