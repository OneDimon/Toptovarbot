from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from aiogram import Bot, Dispatcher, types

from tests.bot_e2e.mock_session import MockBotSession, RecordedCall

REPO_ROOT = Path(__file__).resolve().parents[2]
TGBOT_DIR = REPO_ROOT / "tgbot"

TG_ID_MIN = 990_000_000_000
TG_ID_MAX = 990_000_999_999
DEFAULT_FAKE_TOKEN = "999999999:AAFakeTokenForLocalE2EDriverTestingOnly"


def _bootstrap_env() -> None:
    """Load bot.env if present and ensure sys.path + BOT_TOKEN are ready before importing tgbot.loader."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    if str(TGBOT_DIR) not in sys.path:
        sys.path.insert(0, str(TGBOT_DIR))

    env_file = REPO_ROOT / "bot.env"
    if env_file.exists():
        try:
            from dotenv import load_dotenv
            load_dotenv(env_file, override=False)
        except ImportError:
            pass

    if not os.environ.get("BOT_TOKEN"):
        os.environ["BOT_TOKEN"] = DEFAULT_FAKE_TOKEN


class BotTestDriver:
    """Drives tgbot Dispatcher with Update objects using an in-memory MockBotSession."""

    def __init__(
        self,
        tg_id: int = TG_ID_MIN + 1,
        username: str = "e2e_test_user",
        first_name: str = "TestUser",
        bot: Optional[Bot] = None,
        dp: Optional[Dispatcher] = None,
    ) -> None:
        self.tg_id = tg_id
        self.username = username
        self.first_name = first_name
        self._update_id = 1
        self._message_id = 1
        self.session = MockBotSession()

        if bot is None or dp is None:
            _bootstrap_env()
            import loader  # type: ignore[import-not-found]
            self.dp: Dispatcher = loader.dp
            self.bot: Bot = Bot(
                token=os.environ.get("BOT_TOKEN", DEFAULT_FAKE_TOKEN),
                parse_mode="HTML",
                session=self.session,
            )
            loader.bot = self.bot
        else:
            self.dp = dp
            self.bot = bot
            self.bot.session = self.session

    def _user(self) -> types.User:
        return types.User(
            id=self.tg_id,
            is_bot=False,
            first_name=self.first_name,
            username=self.username,
        )

    def _chat(self) -> types.Chat:
        return types.Chat(
            id=self.tg_id,
            type="private",
            username=self.username,
            first_name=self.first_name,
        )

    def _next_update_id(self) -> int:
        uid = self._update_id
        self._update_id += 1
        return uid

    def _next_message_id(self) -> int:
        mid = self._message_id
        self._message_id += 1
        return mid

    async def send(self, text: str) -> list[RecordedCall]:
        self.session.clear()
        msg = types.Message(
            message_id=self._next_message_id(),
            date=datetime.now(timezone.utc),
            chat=self._chat(),
            from_user=self._user(),
            text=text,
        )
        update = types.Update(update_id=self._next_update_id(), message=msg)
        await self.dp.feed_update(self.bot, update)
        return list(self.session.calls)

    async def press(self, callback_data: str) -> list[RecordedCall]:
        self.session.clear()
        last_msg = types.Message(
            message_id=self._next_message_id(),
            date=datetime.now(timezone.utc),
            chat=self._chat(),
            from_user=types.User(id=self.bot.id, is_bot=True, first_name="TestBot"),
            text="...",
        )
        cb = types.CallbackQuery(
            id=f"cb_{self._update_id}",
            from_user=self._user(),
            chat_instance=str(self.tg_id),
            message=last_msg,
            data=callback_data,
        )
        update = types.Update(update_id=self._next_update_id(), callback_query=cb)
        await self.dp.feed_update(self.bot, update)
        return list(self.session.calls)

    async def contact(self, phone: str, *, owner_id: Optional[int] = None) -> list[RecordedCall]:
        self.session.clear()
        msg = types.Message(
            message_id=self._next_message_id(),
            date=datetime.now(timezone.utc),
            chat=self._chat(),
            from_user=self._user(),
            contact=types.Contact(
                phone_number=phone,
                first_name=self.first_name,
                user_id=self.tg_id if owner_id is None else owner_id,
            ),
        )
        update = types.Update(update_id=self._next_update_id(), message=msg)
        await self.dp.feed_update(self.bot, update)
        return list(self.session.calls)

    async def photo(self, file_path: str) -> list[RecordedCall]:
        self.session.clear()
        p = Path(file_path)
        file_size = p.stat().st_size if p.exists() else 1024
        msg = types.Message(
            message_id=self._next_message_id(),
            date=datetime.now(timezone.utc),
            chat=self._chat(),
            from_user=self._user(),
            photo=[
                types.PhotoSize(
                    file_id=f"fake_photo_{p.name}",
                    file_unique_id=f"uniq_{p.name}",
                    width=800,
                    height=600,
                    file_size=file_size,
                )
            ],
        )
        update = types.Update(update_id=self._next_update_id(), message=msg)
        await self.dp.feed_update(self.bot, update)
        return list(self.session.calls)


def format_calls(calls: list[RecordedCall]) -> str:
    lines: list[str] = []
    for idx, call in enumerate(calls, 1):
        if call.method_name == "answerCallbackQuery":
            lines.append(f"[{idx}] answerCallbackQuery: {call.text or '(ok)'}")
            continue
        if call.method_name in ("sendMessage", "editMessageText", "sendPhoto", "sendDocument"):
            lines.append(f"[{idx}] {call.method_name}:")
            if call.display_text:
                lines.append(call.display_text)
            for row in call.buttons:
                btn_strs = []
                for b in row:
                    if b.callback_data:
                        btn_strs.append(f"[{b.text} -> {b.callback_data}]")
                    elif b.url:
                        btn_strs.append(f"[{b.text} -> {b.url}]")
                    elif b.request_contact:
                        btn_strs.append(f"[{b.text} (contact)]")
                    else:
                        btn_strs.append(f"[{b.text}]")
                lines.append("  " + " ".join(btn_strs))
    return "\n".join(lines) if lines else "(no bot output)"


def _parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CLI driver for tgbot E2E testing")
    parser.add_argument(
        "--user",
        type=int,
        required=True,
        help=f"Test user tg_id in range {TG_ID_MIN}..{TG_ID_MAX}",
    )
    parser.add_argument(
        "action",
        choices=["send", "press", "contact", "photo"],
        help="Action to execute",
    )
    parser.add_argument("value", help="Text, callback_data, phone, or file path")
    args = parser.parse_args(argv)
    if not (TG_ID_MIN <= args.user <= TG_ID_MAX):
        parser.error(f"--user must be in range {TG_ID_MIN}..{TG_ID_MAX}, got {args.user}")
    return args


async def _run_cli(args: argparse.Namespace) -> None:
    driver = BotTestDriver(tg_id=args.user)
    if args.action == "send":
        calls = await driver.send(args.value)
    elif args.action == "press":
        calls = await driver.press(args.value)
    elif args.action == "contact":
        calls = await driver.contact(args.value)
    elif args.action == "photo":
        calls = await driver.photo(args.value)
    else:
        raise ValueError(f"Unknown action: {args.action}")
    print(format_calls(calls))


def main(argv: Optional[list[str]] = None) -> None:
    args = _parse_args(argv)
    asyncio.run(_run_cli(args))


if __name__ == "__main__":
    main()
