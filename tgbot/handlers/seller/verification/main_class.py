"""Хендлер верификации со стороны ПРОДАВЦА.

Флоу:
1. Продавец нажимает "🔐 Пройти верификацию" в меню профиля
2. Проверяем: заполнены локация + минимум 2 контакта
3. Генерируем QR-токен (UUID, TTL 72ч)
4. Отправляем QR-изображение + текстовую ссылку
5. Создаём задание в verification_tasks (status=pending)
6. Рассылаем уведомление верификаторам (грузчики приоритет)
"""
from aiogram import Router, F, types, Bot
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.seller.verification import VerificationDatabase as DB_ver
from database.seller.location_seller import LocationSellerDatabase as DB_loc
from database.general.users import UsersDatabase as DB_users
from handlers.seller.contacts.contacts_class import Contacts
from modules.notification_service import NotificationService
from config_data.config import LINK_BOT

router = Router()

# Имя бота извлекаем из LINK_BOT (https://t.me/BotName → BotName)
def _get_bot_username() -> str:
    return LINK_BOT.rstrip("/").split("/")[-1]


@router.callback_query(F.data == "request_verification")
async def request_verification(call: types.CallbackQuery, state: FSMContext, bot: Bot):
    user_id = call.from_user.id

    # 1. Проверить наличие локации
    location = await DB_loc.get_location(user_id)
    if not location:
        await call.message.answer(
            "❌ <b>Сначала укажите своё местоположение</b>\n\n"
            "Перейдите: Профиль → Место"
        )
        await call.answer()
        return

    # 2. Проверить наличие минимум 2 контактов
    contacts = await Contacts.get_all_contacts(user_id)
    contact_count = sum(
        len(v) for v in contacts.values() if isinstance(v, list)
    )
    if contact_count < 2:
        await call.message.answer(
            "❌ <b>Нужно минимум 2 контакта для верификации</b>\n\n"
            "Добавьте контакты: Профиль → Контактные данные\n"
            "Рекомендуется: Telegram + WhatsApp"
        )
        await call.answer()
        return

    # 3. Генерировать QR-токен
    token = await DB_ver.generate_qr_token(user_id)
    bot_username = _get_bot_username()

    # 4. Отправить QR продавцу
    from modules.qr_generator import generate_verification_qr, get_verification_deep_link
    qr_bytes = generate_verification_qr(bot_username, token)
    deep_link = get_verification_deep_link(bot_username, token)

    caption = (
        "🔐 <b>Ваш QR-код верификации</b>\n\n"
        "📌 Покажите этот QR-код верификатору который придёт "
        "проверить ваше место на рынке.\n\n"
        f"🔗 Или ссылка: <code>{deep_link}</code>\n\n"
        "⏳ Действителен 72 часа.\n"
        "⚠️ При изменении контактов или адреса QR сбросится."
    )

    if qr_bytes:
        await call.message.answer_photo(
            photo=types.BufferedInputFile(qr_bytes, filename="verification_qr.png"),
            caption=caption,
        )
    else:
        await call.message.answer(caption)

    # 5. Создать задание на верификацию
    task_id = await DB_ver.create_task(user_id)
    if not task_id:
        await call.message.answer(
            "ℹ️ Задание на верификацию уже существует. "
            "Ожидайте верификатора."
        )
        await call.answer()
        return

    # 6. Уведомить верификаторов через NotificationService
    await _notify_verifiers(bot, user_id, task_id, location)
    await call.answer("✅ Задание отправлено верификаторам!")


async def _notify_verifiers(bot: Bot, seller_id: int, task_id: int, location: dict):
    """Рассылает уведомление верификаторам о новом задании."""
    from database.general.users import UsersDatabase as DB_users

    # Формируем текст локации
    loc_text = " ".join(filter(None, [
        f"Корпус {location.get('name_of_place','')}",
        f"Сектор {location.get('sector','')}",
        f"Ряд {location.get('line','')}",
        f"Место {location.get('place','')}",
    ]))

    text = (
        f"📍 <b>Новое задание: верификация продавца</b>\n\n"
        f"🏪 Местоположение: {loc_text}\n"
        f"💰 Бонус: 5 коинов (~62 руб)\n\n"
        f"Нажмите кнопку ниже чтобы взять задание:"
    )
    kb = types.InlineKeyboardMarkup(inline_keyboard=[[
        types.InlineKeyboardButton(
            text="✅ Взять задание верификации",
            callback_data=f"take_verification_task:{task_id}"
        )
    ]])

    # TODO: когда появится геолокация — рассылать ближайшим грузчикам
    # Пока: рассылаем всем у кого есть подписка и роль грузчика (location_loader)
    from database.loader.location_loader import LocationLoaderDatabase as DB_ll
    loaders = await DB_ll.get_all_loaders()
    notif = NotificationService(bot)
    for loader in (loaders or []):
        loader_id = loader["user_id"] if isinstance(loader, dict) else loader[0]
        if loader_id != seller_id:
            await notif._safe_send(loader_id, text, reply_markup=kb)
