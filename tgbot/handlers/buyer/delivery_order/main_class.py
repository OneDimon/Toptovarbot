from html import escape
from uuid import uuid4

import httpx
from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from states.states import DeliveryOrderCreate
from services.bot.client import CoreClient

router = Router()


# ── Кнопка "Заказать отгрузку" из меню покупателя ───────────────────────────

@router.callback_query(F.data == "buyer_create_delivery")
async def create_delivery_start(call: types.CallbackQuery, state: FSMContext):
    await state.set_data({"key": uuid4().hex})
    await state.set_state(DeliveryOrderCreate.description)
    await call.message.answer(
        "📦 <b>Новая заявка на отгрузку</b>\n\n"
        "Опишите груз: что нужно перевезти, примерный вес и габариты."
    )
    await call.answer()


@router.message(DeliveryOrderCreate.description, F.text)
async def create_delivery_description(message: types.Message, state: FSMContext):
    value = message.text.strip()
    if not value or len(value) > 2000:
        await message.answer("Введите текст длиной от 1 до 2000 символов.")
        return
    await state.update_data(description=value)
    await state.set_state(DeliveryOrderCreate.address_from)
    await message.answer("📍 Укажите адрес <b>откуда</b> забрать груз:")


@router.message(DeliveryOrderCreate.address_from, F.text)
async def create_delivery_address_from(message: types.Message, state: FSMContext):
    value = message.text.strip()
    if not value or len(value) > 500:
        await message.answer("Введите текст длиной от 1 до 500 символов.")
        return
    await state.update_data(address_from=value)
    await state.set_state(DeliveryOrderCreate.address_to)
    await message.answer("🏁 Укажите адрес <b>куда</b> доставить груз:")


@router.message(DeliveryOrderCreate.address_to, F.text)
async def create_delivery_address_to(message: types.Message, state: FSMContext):
    value = message.text.strip()
    if not value or len(value) > 500:
        await message.answer("Введите текст длиной от 1 до 500 символов.")
        return
    await state.update_data(address_to=value)
    await state.set_state(DeliveryOrderCreate.confirm)

    data = await state.get_data()
    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"delivery_confirm:{data['key']}")],
        [types.InlineKeyboardButton(text="❌ Отменить",    callback_data=f"delivery_cancel:{data['key']}")],
    ])
    await message.answer(
        f"📋 <b>Проверьте заявку:</b>\n\n"
        f"📝 Груз: {escape(data['description'])}\n"
        f"📍 Откуда: {escape(data['address_from'])}\n"
        f"🏁 Куда: {escape(data['address_to'])}",
        reply_markup=kb
    )


@router.callback_query(DeliveryOrderCreate.confirm, F.data.startswith("delivery_confirm:"))
async def create_delivery_confirm(call: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if call.data != f"delivery_confirm:{data.get('key')}":
        await call.answer("Эта заявка уже закрыта.")
        return

    payload = {field: data[field] for field in ("description", "address_from", "address_to")}
    try:
        order = await CoreClient().create_delivery(call.from_user.id, payload, data["key"])
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 403:
            await call.answer("Сначала заполните настройки покупателя.", show_alert=True)
            return
        await call.answer("Заявку не удалось подтвердить. Повторите попытку.", show_alert=True)
        return
    except httpx.RequestError:
        await call.answer("Заявку не удалось подтвердить. Повторите попытку.", show_alert=True)
        return

    await state.clear()
    await call.message.edit_text(f"✅ <b>Заявка #{order['id']} создана!</b>")
    await call.answer()


@router.callback_query(DeliveryOrderCreate.confirm, F.data.startswith("delivery_cancel:"))
async def create_delivery_cancel(call: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if call.data != f"delivery_cancel:{data.get('key')}":
        await call.answer("Эта заявка уже закрыта.")
        return
    await state.clear()
    await call.message.edit_text("❌ Заявка отменена.")
    await call.answer()


@router.callback_query(F.data.regexp(r"^delivery_(confirm|cancel)(:|_create)"))
async def expired_delivery_action(call: types.CallbackQuery):
    await call.answer("Эта заявка уже закрыта.")


# ── История заявок покупателя ────────────────────────────────────────────────

@router.callback_query(F.data == "buyer_my_deliveries")
async def buyer_my_deliveries(call: types.CallbackQuery):
    try:
        orders = await CoreClient().list_deliveries(call.from_user.id)
    except httpx.HTTPError:
        await call.answer("Не удалось открыть заявки. Проверьте настройки покупателя.", show_alert=True)
        return
    if not orders:
        await call.message.answer("📭 Вы ещё не создавали заявок на отгрузку.")
        await call.answer()
        return

    STATUS_LABEL = {
        "new":         "🆕 Ожидает грузчика",
        "taken":       "🟡 Взят грузчиком",
        "in_progress": "🚚 В пути",
        "done":        "✅ Выполнен",
        "cancelled":   "❌ Отменён",
    }
    text = "📋 <b>Ваши заявки на отгрузку:</b>\n\n"
    for order in orders[:10]:
        status = STATUS_LABEL.get(order["status"], order["status"])
        text += f"• <b>#{order['id']}</b> — {escape(order['description'][:35])}...\n  {status}\n\n"

    await call.message.answer(text)
    await call.answer()
