"""NotificationService — универсальный сервис уведомлений.

Отправляет уведомления через Telegram Bot API.
Архитектурно изолирован: при добавлении нового интерфейса
(Mini App push, email, WhatsApp) — добавляем метод сюда,
не трогая хендлеры.
"""
import logging
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(self, bot: Bot):
        self.bot = bot

    async def _safe_send(self, user_id: int, text: str, **kwargs) -> bool:
        """Безопасная отправка — не падает если пользователь заблокировал бота."""
        try:
            await self.bot.send_message(user_id, text, parse_mode="HTML", **kwargs)
            return True
        except TelegramForbiddenError:
            logger.warning(f"[Notifications] user {user_id} заблокировал бота")
            return False
        except TelegramBadRequest as e:
            logger.warning(f"[Notifications] bad request для user {user_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"[Notifications] ошибка для user {user_id}: {e}")
            return False

    # ── Реферальные уведомления ───────────────────────────────────────────────

    async def notify_new_referral(self, sponsor_id: int, new_user_name: str, new_user_id: int):
        """Вышестоящему: зарегистрировался новый реферал."""
        text = (
            f"🎉 <b>Новый реферал в вашей сети!</b>\n\n"
            f"👤 {new_user_name} зарегистрировался по вашей ссылке.\n"
            f"🆔 ID: <code>{new_user_id}</code>\n\n"
            f"💡 Помогите ему активироваться — "
            f"это напрямую увеличит ваш ГО и приблизит следующий статус!"
        )
        await self._safe_send(sponsor_id, text)

    async def notify_referral_subscribed(
        self, sponsor_id: int, referral_name: str, lo_amount: int,
        current_go: int, next_rank: str, go_needed: int
    ):
        """Вышестоящему: реферал оплатил подписку."""
        text = (
            f"💰 <b>Ваш реферал оплатил подписку!</b>\n\n"
            f"👤 {referral_name} активировался.\n"
            f"📈 Ваш ГО вырос на <b>{lo_amount} коинов</b>.\n"
            f"📊 Текущий ГО: {current_go} коинов\n"
        )
        if go_needed > 0:
            text += f"\n⭐ До статуса <b>{next_rank}</b> осталось {go_needed} коинов ГО."
        else:
            text += f"\n✅ Условия статуса <b>{next_rank}</b> выполнены!"
        await self._safe_send(sponsor_id, text)

    async def notify_motivational_inactive(
        self, sponsor_id: int, inactive_count: int,
        active_count: int, go_needed: int, next_rank: str
    ):
        """Мотивационное уведомление: есть неактивные рефералы."""
        text = (
            f"🔔 <b>Напоминание о вашей сети</b>\n\n"
            f"✅ Активных рефералов: {active_count}\n"
            f"😴 Неактивных: {inactive_count}\n\n"
        )
        if go_needed > 0:
            text += (
                f"📊 До статуса <b>{next_rank}</b> осталось {go_needed} коинов ГО.\n"
                f"💡 Активируйте {inactive_count} реферала(ов) — "
                f"и вы закроете статус!"
            )
        else:
            text += "🎯 Поддерживайте активность сети для сохранения статуса."
        await self._safe_send(sponsor_id, text)

    async def notify_rank_up(self, user_id: int, old_rank: str, new_rank: str, bonus: int):
        """Пользователю: повышение статуса."""
        text = (
            f"🏆 <b>Поздравляем! Вы достигли нового статуса!</b>\n\n"
            f"📈 {old_rank} → <b>{new_rank}</b>\n"
            f"💰 Начислен бонус: <b>{bonus} коинов</b> ({bonus * 12} руб)\n\n"
            f"🚀 Продолжайте развивать сеть для достижения следующего уровня!"
        )
        await self._safe_send(user_id, text)

    async def notify_rank_at_risk(self, user_id: int, current_rank: str, days_left: int):
        """Пользователю: статус под угрозой."""
        text = (
            f"⚠️ <b>Статус {current_rank} под угрозой!</b>\n\n"
            f"У вас {days_left} дн. до конца расчётного периода.\n"
            f"Оплатите подписку чтобы подтвердить личный объём."
        )
        await self._safe_send(user_id, text)

    # ── Уведомления об отзывах ────────────────────────────────────────────────

    async def request_review_after_seller_response(
        self, buyer_id: int, seller_name: str,
        interaction_type: str, interaction_ref: int
    ):
        """Покупателю: запрос отзыва о продавце после выбора."""
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        from aiogram.types import InlineKeyboardButton
        builder = InlineKeyboardBuilder()
        builder.row(InlineKeyboardButton(
            text="⭐ Оставить отзыв",
            callback_data=f"leave_review:{interaction_type}:{interaction_ref}:{seller_name}"
        ))
        text = (
            f"📝 <b>Оцените продавца {seller_name}</b>\n\n"
            f"Ваш отзыв помогает другим покупателям выбирать надёжных продавцов.\n"
            f"Это займёт 30 секунд!"
        )
        await self._safe_send(buyer_id, text, reply_markup=builder.as_markup())

    async def request_review_after_delivery(
        self, reviewer_id: int, loader_name: str,
        reviewee_role: str, delivery_id: int
    ):
        """Покупателю/продавцу: запрос отзыва о грузчике после завершения доставки."""
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        from aiogram.types import InlineKeyboardButton
        builder = InlineKeyboardBuilder()
        builder.row(InlineKeyboardButton(
            text="⭐ Оценить грузчика",
            callback_data=f"leave_review:delivery_done:{delivery_id}:{loader_name}"
        ))
        text = (
            f"📦 <b>Доставка завершена!</b>\n\n"
            f"Оцените работу грузчика <b>{loader_name}</b>.\n"
            f"Ваш отзыв помогает поддерживать качество сервиса."
        )
        await self._safe_send(reviewer_id, text, reply_markup=builder.as_markup())

    async def request_review_from_loader_about_buyer(
        self, loader_id: int, buyer_name: str, delivery_id: int
    ):
        """Грузчику: запрос отзыва о покупателе."""
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        from aiogram.types import InlineKeyboardButton
        builder = InlineKeyboardBuilder()
        builder.row(InlineKeyboardButton(
            text="⭐ Оценить покупателя",
            callback_data=f"leave_review:delivery_done:{delivery_id}:{buyer_name}"
        ))
        text = (
            f"✅ <b>Заказ #{delivery_id} выполнен!</b>\n\n"
            f"Оцените покупателя <b>{buyer_name}</b> — "
            f"был ли он пунктуален и вежлив?"
        )
        await self._safe_send(loader_id, text, reply_markup=builder.as_markup())

    async def notify_review_received(self, target_id: int, author_name: str, rating: int):
        """Пользователю: пришёл новый отзыв."""
        stars = "⭐" * rating + "☆" * (5 - rating)
        text = (
            f"💬 <b>Новый отзыв о вас!</b>\n\n"
            f"👤 {author_name} оценил(а) вас: {stars}\n\n"
            f"Посмотрите в вашем профиле."
        )
        await self._safe_send(target_id, text)
