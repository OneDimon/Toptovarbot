import asyncio
import logging
import os
import sys
from pathlib import Path

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

ROOT = Path(__file__).resolve().parents[2]
TGBOT_DIR = ROOT / "tgbot"
if str(TGBOT_DIR) not in sys.path:
    sys.path.insert(0, str(TGBOT_DIR))

from modules.scheduler_jobs import setup_all_schedulers  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger(__name__)


async def main() -> None:
    bot_token = os.getenv("BOT_TOKEN", "")
    if not bot_token:
        raise RuntimeError("BOT_TOKEN is required for scheduler service")
    bot = Bot(token=bot_token)
    scheduler = AsyncIOScheduler()
    await setup_all_schedulers(scheduler, bot)
    logger.info("Standalone scheduler started")
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
