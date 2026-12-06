import os
import sys
import asyncio
import traceback
from loguru import logger
from globals.logger_class import CustomLogger
import loader


# Логирование в файл
logger.add('logs/error_logs/bot_errors.log', format="{time} | {level} | {message}", level="DEBUG", rotation="10 MB", compression="zip", backtrace=True, diagnose=True)

# Глобальный обработчик исключений
def exception_handler(exc_type, exc_value, exc_traceback):
    logger.error(
        f"\n⚠ Необработанное исключение!\n"
        f"Тип ошибки: {exc_type.__name__}\n"
        f"Сообщение: {exc_value}\n"
        f"Стек вызова:\n{''.join(traceback.format_tb(exc_traceback))}"
    )

sys.excepthook = exception_handler

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from modules.scheduler_jobs import setup_all_schedulers

async def main():
    script_directory = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_directory)
    # Создать папки для логов если не существуют
    for log_dir in ['logs/error_logs', 'logs/acton_log', 'logs/error_logs/seller']:
        os.makedirs(log_dir, exist_ok=True)
    # Подключить обработчик ошибок
    loader.dp.error.register(CustomLogger('logs/error_logs/general.log').loging_hanlder_errors)
    # Запустить планировщик задач (по умолчанию вынесен в отдельный процесс services.scheduler)
    if os.getenv("ENABLE_EMBEDDED_SCHEDULER", "0").strip() == "1":
        scheduler = AsyncIOScheduler()
        await setup_all_schedulers(scheduler, loader.bot)
    # Запустить polling
    await loader.dp.start_polling(loader.bot)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except Exception as e:
        logger.exception("Ошибка в asyncio.run(main())")
