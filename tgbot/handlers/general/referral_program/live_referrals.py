"""Риалтайм-кабинет рефералов вышестоящего.

Показывает всех прямых рефералов с их статусами, ЛО и кнопкой
перехода в профиль каждого. Вышестоящий видит кто активен,
кто ещё не оплатил подписку, и сколько ГО не хватает до статуса.
"""
from aiogram import Router, F, types
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.general.referral_program import ReferralDatabase as DB_ref
from database.system.rank_config import RankConfigDatabase as DB_rank
from database.general.reviews import ReviewsDatabase
from database.general.users import UsersDatabase

router = Router()

STATUS_EMOJI = {
    "ASSISTANT": "😴",
    "STAR_1":    "⭐",
    "STAR_2":    "⭐⭐",
    "STAR_3":    "⭐⭐⭐",
    "DIRECTOR":  "👑",
    None:        "😴",
}


@router.callback_query(F.data == "my_referrals_live")
async def show_live_referrals(call: types.CallbackQuery):
    user_id = call.from_user.id

    # Данные спонсора
    my_data    = await DB_ref.get_data_user_ref_program(user_id)
    my_status  = my_data.get("status") or "ASSISTANT"
    my_go      = my_data.get("group_points") or 0
    my_sop     = my_data.get("sop") or 0

    # Следующий статус и сколько не хватает
    next_rank_cfg = await DB_rank.get_next_rank(my_status)

    # Прямые рефералы
    direct = await DB_ref.get_direct_referrals(user_id)

    # Статистика
    stats = await DB_ref.get_referrals_count_by_status(user_id)

    # Заголовок
    text = (
        f"👥 <b>Моя сеть рефералов</b>\n\n"
        f"📊 Статус: {STATUS_EMOJI.get(my_status)} {my_status}\n"
        f"💎 Мой ГО: {my_go} коинов\n"
        f"📈 НСО: {my_sop} коинов\n\n"
        f"✅ Активных: {stats['active']}  😴 Неактивных: {stats['inactive']}\n"
    )

    # Прогресс до следующего статуса
    if next_rank_cfg:
        go_need = max(0, next_rank_cfg[1] - my_sop)
        text += (
            f"\n🎯 До статуса <b>{next_rank_cfg[0]}</b>: "
            f"нужно ещё {go_need} коинов НСО"
        )
    text += "\n\n"

    # Список прямых рефералов (до 20)
    builder = InlineKeyboardBuilder()

    if not direct:
        text += "У вас пока нет рефералов.\n"
        text += "Поделитесь реферальной ссылкой, чтобы начать строить сеть!"
    else:
        text += "<b>Ваши прямые рефералы:</b>\n"
        for ref in direct[:20]:
            ref_id     = ref["user_id"] if isinstance(ref, dict) else ref[1]
            ref_status = (ref.get("status") if isinstance(ref, dict) else ref[7]) or "ASSISTANT"
            ref_lo     = (ref.get("points") if isinstance(ref, dict) else ref[4]) or 0
            ref_go     = (ref.get("group_points") if isinstance(ref, dict) else ref[5]) or 0
            emoji      = STATUS_EMOJI.get(ref_status, "😴")
            active_mark = "🟢" if ref_lo > 0 else "🔴"

            # Имя из таблицы users
            ref_user = await UsersDatabase.get_user_from_user_id(ref_id)
            ref_name = ref_user.get("name") if isinstance(ref_user, dict) else (ref_user[7] if ref_user else f"ID {ref_id}")

            # Рейтинг
            rating_cache = await ReviewsDatabase.get_rating(ref_id)
            rating_str = ""
            if rating_cache and rating_cache[2] > 0:
                rating_str = f"  ⭐{float(rating_cache[1]):.1f}"

            text += (
                f"{active_mark} {emoji} <b>{ref_name}</b>{rating_str}\n"
                f"   ЛО: {ref_lo} · ГО: {ref_go} · {ref_status}\n"
            )

            # Кнопка профиля для каждого реферала
            builder.row(types.InlineKeyboardButton(
                text=f"{'🟢' if ref_lo > 0 else '🔴'} {ref_name} · {ref_status}",
                callback_data=f"view_profile:{ref_id}"
            ))

    builder.row(types.InlineKeyboardButton(
        text="🔄 Обновить",
        callback_data="my_referrals_live"
    ))
    builder.row(types.InlineKeyboardButton(
        text="🏠 В главное меню",
        callback_data="main_menu"
    ))

    await call.message.answer(text, reply_markup=builder.as_markup())
    await call.answer()
