from aiogram import Router, F, types, Bot
from aiogram.fsm.context import FSMContext
import httpx

from services.bot.client import CoreClient
from states.states import DeliveryOrderComplete

router = Router()


def _core_error_code(exc: httpx.HTTPStatusError) -> str:
    try:
        return str((exc.response.json().get("error") or {}).get("code") or "")
    except Exception:
        return ""


def _order_text(order: dict | tuple) -> str:
    """Форматирует заявку для отображения."""
    if isinstance(order, dict):
        match_badge = "📍 <i>Подходит по вашим рядам</i>\n" if order.get("matches_location") else ""
        return (
            f"📦 <b>Заявка #{order['id']}</b>\n"
            f"{match_badge}"
            f"👤 Покупатель ID: <code>{order['buyer_id']}</code>\n"
            f"📝 Описание: {order['description']}\n"
            f"📍 Откуда: {order['address_from']}\n"
            f"🏁 Куда: {order['address_to']}\n"
            f"🕐 Создана: {order.get('created_at') or ''}"
        )
    if isinstance(order, tuple):
        return (
            f"📦 <b>Заявка #{order[0]}</b>\n"
            f"👤 Покупатель ID: <code>{order[1]}</code>\n"
            f"📝 Описание: {order[4]}\n"
            f"📍 Откуда: {order[5]}\n"
            f"🏁 Куда: {order[6]}\n"
            f"🕐 Создана: {order[10]}"
        )
    return str(order)


# ── Список открытых заявок ──────────────────────────────────────────────────

@router.callback_query(F.data == "delivery_open_orders")
async def show_open_orders(call: types.CallbackQuery):
    client = CoreClient()
    try:
        orders = await client.list_loader_open_deliveries(call.from_user.id)
    except httpx.HTTPStatusError as exc:
        code = _core_error_code(exc)
        if code in {"subscription_required", "role_incomplete"}:
            await call.message.answer(
                "❌ <b>Доступ закрыт</b>\n\n"
                "Для просмотра заявок необходимы заполненная локация грузчика и активная подписка.\n"
                "Оформить подписку: /start → Грузчик → Оформить подписку"
            )
            await call.answer()
            return
        await call.message.answer("⚠️ Не удалось загрузить очередь заявок. Попробуйте позже.")
        await call.answer()
        return

    if not orders:
        await call.message.answer("📭 Открытых заявок пока нет. Попробуйте позже.")
        await call.answer()
        return

    for order in orders[:10]:
        kb = types.InlineKeyboardMarkup(inline_keyboard=[[
            types.InlineKeyboardButton(text="✅ Взять заказ", callback_data=f"delivery_take_{order['id']}")
        ]])
        await call.message.answer(_order_text(order), reply_markup=kb)

    await call.answer()


# ── Взять заказ ─────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("delivery_take_"))
async def take_order(call: types.CallbackQuery, bot: Bot):
    order_id = int(call.data.split("_")[-1])
    key = f"bot:take:{call.from_user.id}:{order_id}:{call.message.message_id}"
    client = CoreClient()
    try:
        res = await client.take_delivery(call.from_user.id, order_id, key)
    except httpx.HTTPStatusError as exc:
        code = _core_error_code(exc)
        if code == "delivery_not_available":
            await call.answer("⚠️ Заявка уже взята другим грузчиком.", show_alert=True)
            return
        if code in {"subscription_required", "role_incomplete"}:
            await call.answer("❌ Нужна активная подписка и заполненная локация грузчика.", show_alert=True)
            return
        await call.answer("⚠️ Не удалось взять заявку.", show_alert=True)
        return

    order = res["order"]
    await call.message.edit_text(
        _order_text(order) + "\n\n✅ <b>Вы взяли этот заказ</b>",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[
            types.InlineKeyboardButton(text="🚚 Начать отгрузку", callback_data=f"delivery_start_{order_id}")
        ]])
    )
    await call.answer()


# ── Начать отгрузку ──────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("delivery_start_"))
async def start_order(call: types.CallbackQuery, bot: Bot):
    order_id = int(call.data.split("_")[-1])
    key = f"bot:start:{call.from_user.id}:{order_id}:{call.message.message_id}"
    client = CoreClient()
    try:
        res = await client.start_delivery(call.from_user.id, order_id, key)
    except httpx.HTTPStatusError:
        await call.answer("⚠️ Невозможно начать: заявка не найдена или уже выполняется.", show_alert=True)
        return

    order = res["order"]
    await call.message.edit_text(
        _order_text(order) + "\n\n🚚 <b>Отгрузка началась</b>",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[
            types.InlineKeyboardButton(text="✔️ Завершить заказ", callback_data=f"delivery_done_{order_id}")
        ]])
    )
    await call.answer()


# ── Завершить заказ (FSM: фото → комментарий) ───────────────────────────────

@router.callback_query(F.data.startswith("delivery_done_"))
async def done_order_start(call: types.CallbackQuery, state: FSMContext):
    order_id = int(call.data.split("_")[-1])
    await state.update_data(order_id=order_id)
    await state.set_state(DeliveryOrderComplete.photo)
    await call.message.answer(
        "📸 Сделайте фото подтверждения доставки и отправьте его:"
    )
    await call.answer()


@router.message(DeliveryOrderComplete.photo, F.photo)
async def done_order_photo(message: types.Message, state: FSMContext):
    photo_id = message.photo[-1].file_id
    await state.update_data(photo_id=photo_id)
    await state.set_state(DeliveryOrderComplete.comment)
    await message.answer("💬 Добавьте комментарий к заказу (или напишите «-» если не нужен):")


@router.message(DeliveryOrderComplete.comment, F.text)
async def done_order_comment(message: types.Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    order_id = data["order_id"]
    photo_id = data["photo_id"]
    comment = message.text if message.text != "-" else None
    key = f"bot:complete:{message.from_user.id}:{order_id}:{message.message_id}"

    client = CoreClient()
    try:
        res = await client.complete_delivery(
            message.from_user.id,
            order_id,
            photo_done=photo_id,
            comment_done=comment,
            key=key,
        )
    except httpx.HTTPStatusError:
        await message.answer("⚠️ Не удалось завершить заказ. Попробуйте ещё раз.")
        await state.clear()
        return

    order = res["order"]
    buyer_id = order["buyer_id"]
    await message.answer(f"✅ <b>Заказ #{order_id} успешно завершён!</b>\nСпасибо за работу.")
    await state.clear()

    try:
        from modules.notification_service import NotificationService
        from database.general.users import UsersDatabase

        notif = NotificationService(bot)
        loader_user = await UsersDatabase.get_user_from_user_id(message.from_user.id)
        loader_name = loader_user.get("name") if isinstance(loader_user, dict) else f"Грузчик {message.from_user.id}"
        await notif.request_review_after_delivery(
            reviewer_id=buyer_id,
            loader_name=loader_name,
            reviewee_role="loader",
            delivery_id=order_id,
        )
        if order.get("seller_id"):
            await notif.request_review_after_delivery(
                reviewer_id=order["seller_id"],
                loader_name=loader_name,
                reviewee_role="loader",
                delivery_id=order_id,
            )
        buyer_user = await UsersDatabase.get_user_from_user_id(buyer_id)
        buyer_name = buyer_user.get("name") if isinstance(buyer_user, dict) else f"Покупатель {buyer_id}"
        await notif.request_review_from_loader_about_buyer(
            loader_id=message.from_user.id,
            buyer_name=buyer_name,
            delivery_id=order_id,
        )
    except Exception:
        pass


# ── Мои заказы (история грузчика) ────────────────────────────────────────────

@router.callback_query(F.data == "delivery_my_orders")
async def my_orders(call: types.CallbackQuery):
    client = CoreClient()
    try:
        orders = await client.list_loader_deliveries(call.from_user.id)
    except httpx.HTTPStatusError:
        await call.message.answer("⚠️ Не удалось загрузить ваши заказы.")
        await call.answer()
        return

    if not orders:
        await call.message.answer("📭 У вас пока нет заказов.")
        await call.answer()
        return

    STATUS_EMOJI = {"new": "🆕", "taken": "🟡", "in_progress": "🚚", "done": "✅", "cancelled": "❌"}
    text = "📋 <b>Ваши заказы:</b>\n\n"
    for order in orders[:15]:
        emoji = STATUS_EMOJI.get(order["status"], "•")
        text += f"{emoji} #{order['id']} — {order['description'][:40]}...\n"

    await call.message.answer(text)
    await call.answer()
