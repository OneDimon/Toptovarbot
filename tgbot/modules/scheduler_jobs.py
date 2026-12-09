"""Все APScheduler-задачи проекта в одном месте.

Подключается в main.py при старте бота:
    from modules.scheduler_jobs import setup_all_schedulers
    await setup_all_schedulers(scheduler, bot)
"""
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from aiogram import Bot

logger = logging.getLogger(__name__)


async def run_with_advisory_lock(lock_key: int, fn) -> bool:
    """Выполняет задачу только если удалось захватить PostgreSQL advisory lock."""
    from database.base import BaseDatabase

    conn = None
    try:
        conn = BaseDatabase.connect()
        cur = conn.cursor()
        cur.execute("SELECT pg_try_advisory_lock(%s)", (lock_key,))
        acquired = bool(cur.fetchone()[0])
        if not acquired:
            logger.info("[Scheduler] Задача %s пропущена: уже выполняется другим экземпляром", lock_key)
            return False
        try:
            await fn()
            return True
        finally:
            cur.execute("SELECT pg_advisory_unlock(%s)", (lock_key,))
    finally:
        if conn is not None:
            conn.close()


async def setup_all_schedulers(scheduler: AsyncIOScheduler, bot: Bot):
    """Регистрирует все периодические задачи."""

    # 1. Ежемесячный пересчёт статусов — 15-е число, 00:01
    from modules.rank_calculator import RankCalculator
    calculator = RankCalculator()
    scheduler.add_job(
        lambda: run_with_advisory_lock(900001, calculator.run_monthly_calculation),
        trigger="cron", day=15, hour=0, minute=1,
        id="monthly_rank_calculation", replace_existing=True,
    )
    logger.info("[Scheduler] Зарегистрирован: monthly_rank_calculation (15-е число)")

    # 2. Мотивационные уведомления — каждые 3 дня в 12:00
    scheduler.add_job(
        lambda: _send_motivational_notifications(bot),
        trigger="cron", day="*/3", hour=12, minute=0,
        id="motivational_notifications", replace_existing=True,
    )
    logger.info("[Scheduler] Зарегистрирован: motivational_notifications (каждые 3 дня)")

    # 3. Предупреждение об истекающей подписке — ежедневно в 9:00
    scheduler.add_job(
        lambda: _check_expiring_subscriptions(bot),
        trigger="cron", hour=9, minute=0,
        id="expiring_subscriptions_check", replace_existing=True,
    )
    logger.info("[Scheduler] Зарегистрирован: expiring_subscriptions_check (ежедневно)")

    # 4. Ежечасно: обновление курса ЦБ РФ
    scheduler.add_job(
        lambda: run_with_advisory_lock(900004, _refresh_exchange_rate),
        trigger='cron', minute=5,
        id='refresh_exchange_rate', replace_existing=True,
    )
    logger.info('[Scheduler] Зарегистрирован: refresh_exchange_rate (каждый час)')

    # 5. Ежечасно: истечение QR-токенов и освобождение зависших заданий верификации
    scheduler.add_job(
        lambda: run_with_advisory_lock(900005, lambda: _expire_verification_tasks(bot)),
        trigger='cron', minute=0,
        id='expire_verification_tasks', replace_existing=True,
    )
    logger.info("[Scheduler] Зарегистрирован: expire_verification_tasks (каждый час)")

    scheduler.start()
    logger.info("[Scheduler] Запущен. Активных задач: 5")


async def _send_motivational_notifications(bot: Bot):
    """Рассылает мотивационные уведомления спонсорам у которых есть неактивные рефералы."""
    logger.info("[Scheduler] Старт мотивационных уведомлений")
    try:
        from database.general.referral_program import ReferralDatabase as DB_ref
        from database.system.rank_config import RankConfigDatabase as DB_rank
        from modules.notification_service import NotificationService

        notif = NotificationService(bot)
        all_users = await DB_ref.get_all_users_in_referral()

        for user in all_users:
            user_id = user[1]
            status  = user[7] or "ASSISTANT"
            go      = user[5] or 0
            sop     = user[6] or 0

            stats = await DB_ref.get_referrals_count_by_status(user_id)
            if stats["inactive"] == 0 or stats["total"] == 0:
                continue  # не беспокоим если нет неактивных

            next_rank = await DB_rank.get_next_rank(status)
            if not next_rank:
                continue  # уже максимальный статус

            go_needed = max(0, next_rank[1] - sop)

            await notif.notify_motivational_inactive(
                sponsor_id=user_id,
                inactive_count=stats["inactive"],
                active_count=stats["active"],
                go_needed=go_needed,
                next_rank=next_rank[0],
            )

        logger.info("[Scheduler] Мотивационные уведомления отправлены")
    except Exception as e:
        logger.error(f"[Scheduler] Ошибка мотивационных уведомлений: {e}")


async def _check_expiring_subscriptions(bot: Bot):
    """Уведомляет пользователей об истекающей подписке (за 3 дня)."""
    logger.info("[Scheduler] Проверка истекающих подписок")
    try:
        from datetime import datetime, timedelta
        from database.general.users import UsersDatabase
        from modules.notification_service import NotificationService

        notif  = NotificationService(bot)
        users  = await UsersDatabase.get_users_with_expiring_subscription(days=3)

        for user in users:
            user_id    = user[0]   # USER_ID
            days_left  = user[-1]  # вычисляется в SQL
            # Определить статус
            from database.general.referral_program import ReferralDatabase as DB_ref
            ref = await DB_ref.get_data_user_ref_program(user_id)
            status = ref["status"] if ref else "ASSISTANT"
            await notif.notify_rank_at_risk(user_id, status, int(days_left))

        logger.info(f"[Scheduler] Уведомлено об истекающей подписке: {len(users)} польз.")
    except Exception as e:
        logger.error(f"[Scheduler] Ошибка проверки подписок: {e}")


async def _refresh_exchange_rate():
    """Обновляет курс ЦБ РФ в кеше каждый час."""
    try:
        from database.system.exchange_rates import ExchangeRateDatabase
        rate = await ExchangeRateDatabase._fetch_from_cbr('CNY')
        if rate:
            await ExchangeRateDatabase._save_rate('CNY', rate)
            import logging
            logging.getLogger(__name__).info(f'[Scheduler] Курс CNY обновлён: {rate} руб')
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f'[Scheduler] Ошибка обновления курса: {e}')


async def _expire_verification_tasks(bot):
    """Истечение QR-токенов и освобождение зависших заданий верификации."""
    try:
        from database.seller.verification import VerificationDatabase as DB_ver
        expired = await DB_ver.expire_old_tasks()
        await DB_ver.release_stale_taken_tasks()
        if expired:
            import logging
            logging.getLogger(__name__).info(f"[Scheduler] Истекло заданий верификации: {expired}")
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"[Scheduler] Ошибка expire_verification: {e}")
