"""Хендлер формы отзыва — универсальный для всех ролей и взаимодействий.

Запускается через callback_data = "leave_review:{type}:{ref_id}:{name}"
Где:
  type    = seller_response | delivery_done | buyer_selected
  ref_id  = ID взаимодействия (request_response_seller.id | delivery_order.id)
  name    = имя рецензируемого пользователя (для отображения)

Работает одинаково в ТГ-боте, Mini App (через WebApp.sendData) и REST API.
"""
from aiogram import Router, F, types, Bot
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from states.states import LeaveReview
from database.general.reviews import ReviewsDatabase
from modules.notification_service import NotificationService

router = Router()

# ── Маппинг interaction_type → target_role ───────────────────────────────────
ROLE_MAP = {
    "seller_response": "seller",
    "buyer_selected":  "seller",
    "delivery_done":   "loader",
    "loader_rates_buyer": "buyer",
}


def _stars_keyboard(prefix: str) -> types.InlineKeyboardMarkup:
    """Клавиатура выбора рейтинга 1-5 звёзд."""
    builder = InlineKeyboardBuilder()
    builder.row(
        *[types.InlineKeyboardButton(
            text="⭐" * i,
            callback_data=f"{prefix}:{i}"
        ) for i in range(1, 6)]
    )
    builder.row(types.InlineKeyboardButton(
        text="❌ Пропустить отзыв",
        callback_data="skip_review"
    ))
    return builder.as_markup()


# ── Шаг 1: запуск формы (по кнопке из уведомления) ──────────────────────────

@router.callback_query(F.data.startswith("leave_review:"))
async def start_review(call: types.CallbackQuery, state: FSMContext):
    parts = call.data.split(":", 3)
    # leave_review : type : ref_id : name
    interaction_type = parts[1]
    interaction_ref  = int(parts[2])
    target_name      = parts[3] if len(parts) > 3 else "участник"

    # Проверить что отзыв ещё не оставлен
    can = await ReviewsDatabase.can_leave_review(
        call.from_user.id, interaction_type, interaction_ref
    )
    if not can:
        await call.answer("Вы уже оставили отзыв об этом взаимодействии.", show_alert=True)
        return

    await state.set_state(LeaveReview.rating)
    await state.update_data(
        interaction_type=interaction_type,
        interaction_ref=interaction_ref,
        target_name=target_name,
    )
    await call.message.answer(
        f"⭐ <b>Оцените {target_name}</b>\n\nВыберите количество звёзд:",
        reply_markup=_stars_keyboard("rate")
    )
    await call.answer()


# ── Шаг 2: выбор рейтинга ────────────────────────────────────────────────────

@router.callback_query(LeaveReview.rating, F.data.startswith("rate:"))
async def choose_rating(call: types.CallbackQuery, state: FSMContext):
    rating = int(call.data.split(":")[1])
    await state.update_data(rating=rating)
    await state.set_state(LeaveReview.review_text)

    data = await state.get_data()
    stars = "⭐" * rating + "☆" * (5 - rating)

    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(
        text="➡️ Пропустить текст",
        callback_data="skip_review_text"
    ))

    await call.message.edit_text(
        f"Вы выбрали: {stars}\n\n"
        f"📝 Напишите комментарий (необязательно) или нажмите «Пропустить»:",
        reply_markup=builder.as_markup()
    )
    await call.answer()


# ── Шаг 3а: текст отзыва введён ──────────────────────────────────────────────

@router.message(LeaveReview.review_text, F.text)
async def enter_review_text(message: types.Message, state: FSMContext):
    await state.update_data(review_text=message.text)
    await _show_confirm(message, state)


# ── Шаг 3б: пропустить текст ─────────────────────────────────────────────────

@router.callback_query(LeaveReview.review_text, F.data == "skip_review_text")
async def skip_review_text(call: types.CallbackQuery, state: FSMContext):
    await state.update_data(review_text="")
    await _show_confirm(call.message, state, edit=True)
    await call.answer()


async def _show_confirm(msg, state: FSMContext, edit=False):
    data = await state.get_data()
    rating = data.get("rating", 5)
    text   = data.get("review_text", "")
    name   = data.get("target_name", "участник")
    stars  = "⭐" * rating + "☆" * (5 - rating)

    preview = (
        f"📋 <b>Ваш отзыв о {name}:</b>\n\n"
        f"{stars}\n"
        + (f"💬 {text}\n" if text else "")
        + "\nОтправить?"
    )
    builder = InlineKeyboardBuilder()
    builder.row(
        types.InlineKeyboardButton(text="✅ Отправить", callback_data="confirm_review"),
        types.InlineKeyboardButton(text="✏️ Изменить", callback_data="edit_review"),
    )
    await state.set_state(LeaveReview.confirm)
    if edit:
        await msg.edit_text(preview, reply_markup=builder.as_markup())
    else:
        await msg.answer(preview, reply_markup=builder.as_markup())


# ── Шаг 4: подтверждение и сохранение ────────────────────────────────────────

@router.callback_query(LeaveReview.confirm, F.data == "confirm_review")
async def confirm_review(call: types.CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    author_id        = call.from_user.id
    interaction_type = data["interaction_type"]
    interaction_ref  = data["interaction_ref"]
    rating           = data["rating"]
    review_text      = data.get("review_text", "")
    target_name      = data.get("target_name", "")

    # Определить target_id и role по типу взаимодействия
    target_id, target_role = await _resolve_target(
        interaction_type, interaction_ref, author_id
    )

    if not target_id:
        await call.message.edit_text("⚠️ Не удалось определить получателя отзыва.")
        await state.clear()
        await call.answer()
        return

    from services.bot.client import CoreClient

    core_client = CoreClient()
    key = f"bot:review:{author_id}:{interaction_type}:{interaction_ref}"
    res = await core_client.create_review(
        author_id=author_id,
        interaction_type=interaction_type,
        interaction_ref=interaction_ref,
        rating=rating,
        review_text=review_text,
        key=key,
    )
    review_id = res["review"]["id"]

    if review_id:
        await call.message.edit_text(
            f"✅ <b>Отзыв отправлен!</b>\n\n"
            f"Спасибо за оценку. Ваш отзыв помогает сообществу."
        )
        # Уведомить рецензируемого
        notif = NotificationService(bot)
        author_name = call.from_user.full_name or f"Пользователь {author_id}"
        await notif.notify_review_received(target_id, author_name, rating)
    else:
        await call.message.edit_text("ℹ️ Вы уже оставляли отзыв об этом взаимодействии.")

    await state.clear()
    await call.answer()


@router.callback_query(LeaveReview.confirm, F.data == "edit_review")
async def edit_review(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(LeaveReview.rating)
    data = await state.get_data()
    await call.message.edit_text(
        f"Выберите новую оценку для {data.get('target_name', 'участника')}:",
        reply_markup=_stars_keyboard("rate")
    )
    await call.answer()


@router.callback_query(F.data == "skip_review")
async def skip_review(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("Отзыв пропущен. Вы можете вернуться и оставить его позже.")
    await call.answer()


# ── Вспомогательная: определить target по взаимодействию ─────────────────────

async def _resolve_target(
    interaction_type: str,
    interaction_ref: int,
    author_id: int,
) -> tuple[int | None, str]:
    """Определяет кому адресован отзыв и его роль по типу взаимодействия."""

    if interaction_type in ("seller_response", "buyer_selected"):
        # Покупатель оценивает продавца
        from database.seller.request_response_seller.request_response_seller import (
            RequestResponseSellerDatabase as DB_rr
        )
        result = await DB_rr.get_seller_id_by_request(interaction_ref, author_id)
        return result, "seller"

    elif interaction_type == "delivery_done":
        # Покупатель/продавец оценивают грузчика
        from database.loader.delivery_order import DeliveryOrderDatabase as DB_delivery
        order = await DB_delivery.get_order_by_id(interaction_ref)
        if not order:
            return None, ""
        # Если автор = покупатель → оцениваем грузчика
        if order[1] == author_id:
            return order[2], "loader"   # loader_id
        # Если автор = продавец → тоже оцениваем грузчика
        if order[3] == author_id:
            return order[2], "loader"
        return None, ""

    elif interaction_type == "loader_rates_buyer":
        # Грузчик оценивает покупателя
        from database.loader.delivery_order import DeliveryOrderDatabase as DB_delivery
        order = await DB_delivery.get_order_by_id(interaction_ref)
        if not order:
            return None, ""
        return order[1], "buyer"   # buyer_id

    return None, ""
