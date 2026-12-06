"""Профиль пользователя с рейтингом и отзывами.

Универсальный — данные одинаковы для ТГ-бота, Mini App и REST API.
В ТГ отображается как сообщение с inline-кнопками.
В Mini App / API возвращается JSON (через FastAPI endpoint).
"""
from aiogram import Router, F, types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.general.reviews import ReviewsDatabase
from database.general.referral_program import ReferralDatabase as DB_ref
from database.general.users import UsersDatabase

router = Router()

ROLE_LABELS = {
    "seller": "Как продавец",
    "buyer":  "Как покупатель",
    "loader": "Как грузчик",
}

STATUS_EMOJI = {
    "ASSISTANT": "👤",
    "STAR_1":    "⭐",
    "STAR_2":    "⭐⭐",
    "STAR_3":    "⭐⭐⭐",
    "DIRECTOR":  "👑",
}


async def build_profile_text(user_id: int) -> str:
    """Формирует текст профиля — используется и в ТГ, и в API."""
    user = await UsersDatabase.get_user_from_user_id(user_id)
    ref_data = await DB_ref.get_data_user_ref_program(user_id)
    rating_cache = await ReviewsDatabase.get_rating(user_id)

    name = user["name"] if user else f"Пользователь {user_id}"
    city = (user.get("city") if user else None) or "не указан"
    org = (user.get("organization") if user else None) or ""
    status = ref_data.get("status") if ref_data else "ASSISTANT"
    status_emoji = STATUS_EMOJI.get(status, "👤")
    balance = ref_data.get("balance") if ref_data else 0

    # Верификация
    from database.seller.verification import VerificationDatabase as DB_ver
    is_verified = await DB_ver.is_verified(user_id)
    verified_badge = ' ✅' if is_verified else ' ☑️'

    # Рейтинг
    rating_line = ReviewsDatabase.format_profile_rating(rating_cache)

    # По ролям
    role_lines = ""
    if isinstance(rating_cache, dict):
        if rating_cache.get("as_seller_avg"):
            role_lines += f"\n   🛍 Продавец: {'⭐' * round(float(rating_cache['as_seller_avg']))}"
        if rating_cache.get("as_buyer_avg"):
            role_lines += f"\n   🛒 Покупатель: {'⭐' * round(float(rating_cache['as_buyer_avg']))}"
        if rating_cache.get("as_loader_avg"):
            role_lines += f"\n   🚛 Грузчик: {'⭐' * round(float(rating_cache['as_loader_avg']))}"
    elif rating_cache:
        if rating_cache[5]:
            role_lines += f"\n   🛍 Продавец: {'⭐' * round(float(rating_cache[5]))}"
        if rating_cache[6]:
            role_lines += f"\n   🛒 Покупатель: {'⭐' * round(float(rating_cache[6]))}"
        if rating_cache[7]:
            role_lines += f"\n   🚛 Грузчик: {'⭐' * round(float(rating_cache[7]))}"

    text = (
        f"{status_emoji} <b>{name}</b>{verified_badge}\n"
        f"📍 {city}"
        + (f" · {org}" if org else "") + "\n\n"
        f"{rating_line}"
        + (role_lines or "") + "\n\n"
        f"💰 Баланс: {balance} коинов\n"
        f"📊 Статус: {status}"
    )
    return text


async def build_profile_markup(user_id: int, viewer_id: int) -> types.InlineKeyboardMarkup:
    """Кнопки профиля."""
    builder = InlineKeyboardBuilder()

    # Просмотр отзывов
    builder.row(types.InlineKeyboardButton(
        text="💬 Все отзывы",
        callback_data=f"view_reviews:{user_id}:all:0"
    ))

    # Фильтры по ролям
    builder.row(
        types.InlineKeyboardButton(
            text="🛍 Как продавец",
            callback_data=f"view_reviews:{user_id}:seller:0"
        ),
        types.InlineKeyboardButton(
            text="🚛 Как грузчик",
            callback_data=f"view_reviews:{user_id}:loader:0"
        ),
    )

    # Назад
    builder.row(types.InlineKeyboardButton(
        text="🏠 В главное меню",
        callback_data="main_menu"
    ))
    return builder.as_markup()


# ── Показать профиль (свой) ──────────────────────────────────────────────────

@router.callback_query(F.data == "my_profile")
async def show_my_profile(call: types.CallbackQuery):
    text   = await build_profile_text(call.from_user.id)
    markup = await build_profile_markup(call.from_user.id, call.from_user.id)
    await call.message.answer(text, reply_markup=markup)
    await call.answer()


# ── Показать профиль другого пользователя ────────────────────────────────────

@router.callback_query(F.data.startswith("view_profile:"))
async def show_other_profile(call: types.CallbackQuery):
    target_id = int(call.data.split(":")[1])
    text   = await build_profile_text(target_id)
    markup = await build_profile_markup(target_id, call.from_user.id)
    await call.message.answer(text, reply_markup=markup)
    await call.answer()


# ── Просмотр отзывов с пагинацией ────────────────────────────────────────────

@router.callback_query(F.data.startswith("view_reviews:"))
async def view_reviews(call: types.CallbackQuery):
    _, target_id_str, role, offset_str = call.data.split(":")
    target_id = int(target_id_str)
    offset    = int(offset_str)
    PAGE_SIZE = 5

    reviews = await ReviewsDatabase.get_reviews_about_user(
        target_id,
        role=None if role == "all" else role,
        limit=PAGE_SIZE,
        offset=offset,
    )

    if not reviews:
        await call.answer("Отзывов пока нет.", show_alert=True)
        return

    lines = []
    for rev in reviews:
        # rev: ID, AUTHOR_ID, TARGET_ID, RATING, TEXT, TYPE, REF, ROLE, VERIFIED, CREATED_AT, author_name
        stars    = "⭐" * rev[3] + "☆" * (5 - rev[3])
        verified = " ✓" if rev[8] else ""
        author   = rev[-1] or f"ID {rev[1]}"
        date_str = rev[9].strftime("%d.%m.%Y") if rev[9] else ""
        text_part = f"\n   💬 {rev[4]}" if rev[4] else ""
        role_label = ROLE_LABELS.get(rev[7], rev[7])
        lines.append(
            f"{stars}{verified} · {author} ({role_label}) · {date_str}"
            + text_part
        )

    role_title = ROLE_LABELS.get(role, "Все роли") if role != "all" else "Все отзывы"
    text = f"💬 <b>{role_title}</b>\n\n" + "\n\n".join(lines)

    builder = InlineKeyboardBuilder()
    if offset > 0:
        builder.row(types.InlineKeyboardButton(
            text="◀️ Назад",
            callback_data=f"view_reviews:{target_id}:{role}:{offset - PAGE_SIZE}"
        ))
    if len(reviews) == PAGE_SIZE:
        builder.row(types.InlineKeyboardButton(
            text="▶️ Ещё",
            callback_data=f"view_reviews:{target_id}:{role}:{offset + PAGE_SIZE}"
        ))
    builder.row(types.InlineKeyboardButton(
        text="↩️ Профиль",
        callback_data=f"view_profile:{target_id}"
    ))

    await call.message.answer(text, reply_markup=builder.as_markup())
    await call.answer()
