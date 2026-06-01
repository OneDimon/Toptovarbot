"""Хендлер верификации со стороны ВЕРИФИКАТОРА.

Флоу после сканирования QR (deep link: /start verify_TOKEN):
1. Бот определяет токен из /start
2. Находит продавца по токену
3. Верификатор вводит контакты продавца по одному (TG, WA, VK)
4. Каждый контакт сравнивается с БД (нечувствительно к регистру)
5. Если совпало 2+ → делает фото места → верификация подтверждена
6. Продавцу: уведомление ✅ + значок verified
7. Верификатору: бонус 5 коинов на баланс

Верификатор также может взять задание через список заданий
без QR-сканирования — но финальное подтверждение всё равно
требует QR (защита от фальсификации).
"""
from aiogram import Router, F, types, Bot
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from states.states import VerifierFlow
from database.seller.verification import VerificationDatabase as DB_ver
from database.general.reviews import ReviewsDatabase
from modules.notification_service import NotificationService
from database.general.history_transaction import HistoryTransactionDatabase as DB_hist

router = Router()

CONTACT_LABELS = {
    "telegram":     "Telegram (например @username)",
    "whatsapplink": "WhatsApp ссылка (например https://wa.me/...)",
    "adminvklink":  "VK страница (например https://vk.com/...)",
}


# ── Взять задание из списка ───────────────────────────────────────────────────

@router.callback_query(F.data.startswith("take_verification_task:"))
async def take_verification_task(call: types.CallbackQuery, state: FSMContext):
    task_id = int(call.data.split(":")[1])
    verifier_id = call.from_user.id

    # Нельзя верифицировать самого себя
    task = await DB_ver.get_task_by_id(task_id)
    if not task:
        await call.answer("Задание не найдено.", show_alert=True)
        return
    if task["seller_id"] == verifier_id:
        await call.answer("❌ Нельзя верифицировать собственный аккаунт.", show_alert=True)
        return

    success = await DB_ver.take_task(task_id, verifier_id)
    if not success:
        await call.answer("Задание уже взято другим верификатором.", show_alert=True)
        return

    await state.update_data(task_id=task_id, seller_id=task["seller_id"])
    await call.message.answer(
        f"✅ <b>Вы взяли задание верификации!</b>\n\n"
        f"🏪 Продавец: <b>{task.get('seller_name', 'неизвестно')}</b>\n"
        f"📍 Место: {task.get('name_of_place','')} ряд {task.get('line','')} место {task.get('place','')}\n\n"
        f"Подойдите к продавцу и попросите показать <b>QR-код</b> из его бота.\n"
        f"После сканирования QR начнётся проверка контактов.\n\n"
        f"Или нажмите кнопку ниже если продавец рядом и вы готовы проверить:",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[
            types.InlineKeyboardButton(
                text="📱 Начать проверку контактов",
                callback_data=f"start_contact_check:{task_id}"
            )
        ]])
    )
    await call.answer()


# ── Вход через /start verify_TOKEN (сканирование QR) ─────────────────────────

async def handle_verify_start(message: types.Message, state: FSMContext, token: str):
    """Вызывается из user_class.py когда /start содержит verify_TOKEN."""
    verifier_id = message.from_user.id

    seller = await DB_ver.get_seller_by_token(token)
    if not seller:
        await message.answer(
            "❌ <b>QR-код недействителен или истёк срок действия</b>\n\n"
            "Попросите продавца сгенерировать новый QR-код."
        )
        return

    seller_id = seller["user_id"]

    # Нельзя верифицировать самого себя
    if seller_id == verifier_id:
        await message.answer("❌ Нельзя верифицировать собственный аккаунт.")
        return

    # Найти активное задание
    task = await DB_ver.get_active_task_for_verifier(verifier_id)
    if not task or task["seller_id"] != seller_id:
        await message.answer(
            "⚠️ Сначала возьмите задание из списка заданий верификации.\n"
            "Перейдите: Грузчик → Задания верификации"
        )
        return

    # QR верный — начинаем проверку контактов
    await state.update_data(
        task_id=task["id"],
        seller_id=seller_id,
        seller_name=seller.get("name", ""),
        contacts_to_check=[],
        contacts_matched=0,
    )
    await _start_contact_check(message, state, task["id"], seller_id)


async def _start_contact_check(
    source: types.Message | types.CallbackQuery,
    state: FSMContext,
    task_id: int,
    seller_id: int,
):
    """Инициирует FSM проверки контактов."""
    # Получить список контактов продавца из БД
    contacts = await DB_ver.get_seller_contacts_for_check(seller_id)
    if not contacts:
        msg = "❌ У продавца нет контактов для проверки."
        if isinstance(source, types.CallbackQuery):
            await source.message.answer(msg)
        else:
            await source.answer(msg)
        return

    # Сохранить список контактов в state
    contacts_list = [
        {"type": c["contacts_type"], "value": c["contacts"]}
        if isinstance(c, dict)
        else {"type": c[0], "value": c[1]}
        for c in contacts
    ]
    await state.update_data(
        contacts_list=contacts_list,
        current_contact_index=0,
        matched_count=0,
    )

    # Задать первый контакт
    await _ask_next_contact(source, state)


@router.callback_query(F.data.startswith("start_contact_check:"))
async def start_contact_check_callback(call: types.CallbackQuery, state: FSMContext):
    task_id = int(call.data.split(":")[1])
    data = await state.get_data()
    seller_id = data.get("seller_id")
    if not seller_id:
        task = await DB_ver.get_task_by_id(task_id)
        seller_id = task["seller_id"] if task else None
    if not seller_id:
        await call.answer("Ошибка: задание не найдено.", show_alert=True)
        return
    await state.update_data(task_id=task_id, seller_id=seller_id)
    await _start_contact_check(call, state, task_id, seller_id)
    await call.answer()


async def _ask_next_contact(
    source: types.Message | types.CallbackQuery,
    state: FSMContext,
):
    """Задаёт следующий контакт на проверку."""
    data = await state.get_data()
    contacts_list = data.get("contacts_list", [])
    idx = data.get("current_contact_index", 0)

    send = (
        source.message.answer
        if isinstance(source, types.CallbackQuery)
        else source.answer
    )

    if idx >= len(contacts_list):
        # Все контакты проверены — переходим к фото
        await state.set_state(VerifierFlow.take_photo)
        await send(
            "📸 <b>Отлично! Теперь сделайте фото</b>\n\n"
            "На фото должны быть видны номер <b>ряда и места</b> продавца."
        )
        return

    contact = contacts_list[idx]
    ctype = contact["type"]
    label = CONTACT_LABELS.get(ctype, ctype)

    await state.set_state(VerifierFlow.enter_telegram if ctype == "telegram"
                          else VerifierFlow.enter_whatsapp if ctype == "whatsapplink"
                          else VerifierFlow.enter_vk)

    matched = data.get("matched_count", 0)
    await send(
        f"📋 <b>Проверка контакта {idx + 1} из {len(contacts_list)}</b>\n\n"
        f"Введите {label} продавца, которого проверяете:\n"
        f"(совпало: {matched}/{len(contacts_list)})"
    )


# ── FSM: ввод контактов ───────────────────────────────────────────────────────

async def _process_contact_input(message: types.Message, state: FSMContext):
    data = await state.get_data()
    contacts_list = data.get("contacts_list", [])
    idx = data.get("current_contact_index", 0)
    matched_count = data.get("matched_count", 0)
    task_id = data["task_id"]
    seller_id = data["seller_id"]

    if idx >= len(contacts_list):
        return

    contact = contacts_list[idx]
    submitted = message.text.strip()

    # Сохранить результат проверки контакта
    is_match = await DB_ver.save_contact_check(
        task_id=task_id,
        contact_type=contact["type"],
        expected_value=contact["value"],
        submitted_value=submitted,
    )

    if is_match:
        matched_count += 1
        await message.answer(f"✅ Контакт совпал! ({matched_count} совпадений)")
    else:
        await message.answer("❌ Контакт не совпал, продолжаем проверку.")

    await state.update_data(
        current_contact_index=idx + 1,
        matched_count=matched_count,
    )
    await _ask_next_contact(message, state)


@router.message(VerifierFlow.enter_telegram, F.text)
async def process_telegram(message: types.Message, state: FSMContext):
    await _process_contact_input(message, state)


@router.message(VerifierFlow.enter_whatsapp, F.text)
async def process_whatsapp(message: types.Message, state: FSMContext):
    await _process_contact_input(message, state)


@router.message(VerifierFlow.enter_vk, F.text)
async def process_vk(message: types.Message, state: FSMContext):
    await _process_contact_input(message, state)


# ── FSM: фото места ───────────────────────────────────────────────────────────

@router.message(VerifierFlow.take_photo, F.photo)
async def process_photo(message: types.Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    task_id = data["task_id"]
    seller_id = data["seller_id"]
    matched_count = data.get("matched_count", 0)
    photo_id = message.photo[-1].file_id

    # Подсчитать финальное количество совпадений
    total_matched = await DB_ver.count_matched_contacts(task_id)

    if total_matched >= 2:
        # ✅ Верификация пройдена
        success = await DB_ver.confirm_verification(
            task_id=task_id,
            seller_id=seller_id,
            verifier_id=message.from_user.id,
            location_photo=photo_id,
            contacts_matched=total_matched,
        )
        await state.clear()

        await message.answer(
            f"🎉 <b>Верификация подтверждена!</b>\n\n"
            f"Совпало контактов: {total_matched}\n"
            f"💰 Вам начислено <b>5 коинов</b> за верификацию!"
        )

        # Начислить бонус верификатору
        await DB_hist.set_history_transaction(
            message.from_user.id, 5, "verification_bonus"
        )
        await DB_ver.mark_bonus_paid(task_id)

        # Уведомить продавца
        notif = NotificationService(bot)
        await notif._safe_send(
            seller_id,
            "✅ <b>Ваш аккаунт верифицирован!</b>\n\n"
            "Теперь рядом с вашим именем отображается значок ✅.\n"
            "Покупатели видят что вы реальный продавец на рынке."
        )

    else:
        # ❌ Недостаточно совпадений
        await DB_ver.reject_verification(task_id)
        await state.clear()
        await message.answer(
            f"❌ <b>Верификация не пройдена</b>\n\n"
            f"Совпало только {total_matched} контакт(а) из требуемых 2.\n"
            f"Продавец может обновить данные и повторить попытку."
        )

        # Уведомить продавца об отказе
        notif = NotificationService(bot)
        await notif._safe_send(
            seller_id,
            "⚠️ <b>Верификация не пройдена</b>\n\n"
            f"Верификатор смог подтвердить только {total_matched} из 2 контактов.\n"
            "Проверьте правильность контактов в профиле и повторите запрос."
        )


# ── Список открытых заданий верификации ───────────────────────────────────────

@router.callback_query(F.data == "verification_tasks_list")
async def show_verification_tasks(call: types.CallbackQuery):
    tasks = await DB_ver.get_open_tasks()

    if not tasks:
        await call.message.answer(
            "📭 Открытых заданий верификации нет.\n"
            "Новые задания появляются когда продавцы запрашивают верификацию."
        )
        await call.answer()
        return

    text = "📋 <b>Задания верификации продавцов</b>\n\n"
    builder = InlineKeyboardBuilder()

    for task in tasks:
        t = task if isinstance(task, dict) else {}
        name = t.get("seller_name", "Продавец")
        place = f"ряд {t.get('line','-')} место {t.get('place','-')}"
        text += f"🏪 <b>{name}</b> · {place}\n"

        builder.row(types.InlineKeyboardButton(
            text=f"✅ {name} · {place}",
            callback_data=f"take_verification_task:{t.get('id')}"
        ))

    builder.row(types.InlineKeyboardButton(
        text="🔄 Обновить список",
        callback_data="verification_tasks_list"
    ))

    await call.message.answer(text, reply_markup=builder.as_markup())
    await call.answer()
