"""Хендлер вывода средств — заявка на вывод коинов.

MVP: ручное подтверждение администратором.
Поддерживаемые направления: USDT TRC20, USDT ERC20, BTC, Банковская карта РФ.
"""
from aiogram import Router, F, types
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.state import StatesGroup, State
from database.payment.coins_wallet import CoinsWalletDatabase as DB_wallet
from database.system.exchange_rates import ExchangeRateDatabase as DB_rate

router = Router()

WALLET_TYPES = {
    "usdt_trc20": "USDT TRC20",
    "usdt_erc20": "USDT ERC20",
    "btc":        "Bitcoin",
    "bank_card":  "Банковская карта РФ",
}
MIN_WITHDRAWAL_COINS = 10  # минимум коинов для вывода


class WithdrawalStates(StatesGroup):
    choose_type   = State()
    enter_address = State()
    enter_amount  = State()
    confirm       = State()


@router.callback_query(F.data == "out_balance")
async def withdrawal_menu(call: types.CallbackQuery, state: FSMContext):
    balance = await DB_wallet.get_balance(call.from_user.id)
    rate    = await DB_rate.get_cny_rate()

    if balance < MIN_WITHDRAWAL_COINS:
        await call.message.answer(
            f"❌ Минимальный вывод: {MIN_WITHDRAWAL_COINS} коинов\n"
            f"Ваш баланс: {balance:.2f} коинов"
        )
        await call.answer()
        return

    builder = InlineKeyboardBuilder()
    for key, label in WALLET_TYPES.items():
        builder.row(types.InlineKeyboardButton(
            text=label,
            callback_data=f"withdraw_type:{key}"
        ))
    builder.row(types.InlineKeyboardButton(text="◀️ Назад", callback_data="balance_menu"))

    await state.set_state(WithdrawalStates.choose_type)
    await call.message.answer(
        f"💸 <b>Вывод средств</b>\n\n"
        f"Баланс: <b>{balance:.2f} коинов</b> = {balance * rate:.0f} руб\n\n"
        f"Выберите способ вывода:",
        reply_markup=builder.as_markup()
    )
    await call.answer()


@router.callback_query(WithdrawalStates.choose_type, F.data.startswith("withdraw_type:"))
async def choose_wallet_type(call: types.CallbackQuery, state: FSMContext):
    wallet_type = call.data.split(":")[1]
    await state.update_data(wallet_type=wallet_type)
    await state.set_state(WithdrawalStates.enter_address)

    prompts = {
        "usdt_trc20": "Введите адрес USDT TRC20 (начинается с T):",
        "usdt_erc20": "Введите адрес USDT ERC20 (начинается с 0x):",
        "btc":        "Введите Bitcoin-адрес:",
        "bank_card":  "Введите номер карты (16 цифр):",
    }
    await call.message.answer(prompts.get(wallet_type, "Введите адрес:"))
    await call.answer()


@router.message(WithdrawalStates.enter_address, F.text)
async def enter_address(message: types.Message, state: FSMContext):
    address = message.text.strip()
    if len(address) < 10:
        await message.answer("❌ Некорректный адрес. Попробуйте ещё раз:")
        return
    await state.update_data(wallet_address=address)
    await state.set_state(WithdrawalStates.enter_amount)

    balance = await DB_wallet.get_balance(message.from_user.id)
    rate    = await DB_rate.get_cny_rate()

    await message.answer(
        f"💰 Доступно: <b>{balance:.2f} коинов</b> = {balance * rate:.0f} руб\n\n"
        f"Введите количество коинов для вывода (минимум {MIN_WITHDRAWAL_COINS}):"
    )


@router.message(WithdrawalStates.enter_amount, F.text)
async def enter_amount(message: types.Message, state: FSMContext):
    try:
        coins = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer("❌ Введите число, например: 50")
        return

    if coins < MIN_WITHDRAWAL_COINS:
        await message.answer(f"❌ Минимальный вывод: {MIN_WITHDRAWAL_COINS} коинов")
        return

    balance = await DB_wallet.get_balance(message.from_user.id)
    if coins > balance:
        await message.answer(f"❌ Недостаточно коинов. Баланс: {balance:.2f}")
        return

    rate   = await DB_rate.get_cny_rate()
    rub    = round(coins * rate, 2)
    data   = await state.get_data()
    wallet_label = WALLET_TYPES.get(data["wallet_type"], data["wallet_type"])

    await state.update_data(coins_amount=coins, rub_amount=rub, yuan_rate=rate)
    await state.set_state(WithdrawalStates.confirm)

    builder = InlineKeyboardBuilder()
    builder.row(
        types.InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_withdrawal"),
        types.InlineKeyboardButton(text="❌ Отмена",      callback_data="cancel_withdrawal"),
    )
    await message.answer(
        f"📋 <b>Заявка на вывод</b>\n\n"
        f"Способ: {wallet_label}\n"
        f"Адрес: <code>{data['wallet_address']}</code>\n"
        f"Сумма: <b>{coins:.2f} коинов</b> = {rub:.2f} руб\n"
        f"Курс: 1 коин = {rate:.2f} руб\n\n"
        f"⏳ Обработка 1-24 часа.",
        reply_markup=builder.as_markup()
    )


@router.callback_query(WithdrawalStates.confirm, F.data == "confirm_withdrawal")
async def confirm_withdrawal(call: types.CallbackQuery, state: FSMContext, bot: types.Bot):
    data    = await state.get_data()
    user_id = call.from_user.id
    coins   = data["coins_amount"]
    rub     = data["rub_amount"]
    rate    = data["yuan_rate"]

    # Заморозить коины (списать)
    success, new_balance = await DB_wallet.spend_coins(
        user_id, coins, f"Заявка на вывод: {coins} коинов"
    )
    if not success:
        await call.message.answer("❌ Ошибка списания. Обратитесь в поддержку.")
        await state.clear()
        await call.answer()
        return

    # Создать заявку в БД
    from database import base as db_base
    await db_base.BaseDatabase().query_database(
        db_base.BaseDatabase(),
        """INSERT INTO withdrawal_requests
           (user_id, coins_amount, rub_amount, yuan_rate, wallet_address, wallet_type)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (user_id, coins, rub, rate, data["wallet_address"], data["wallet_type"])
    )

    await state.clear()
    await call.message.edit_text(
        f"✅ <b>Заявка на вывод создана!</b>\n\n"
        f"Сумма: {coins:.2f} коинов = {rub:.2f} руб\n"
        f"Адрес: <code>{data['wallet_address']}</code>\n"
        f"Новый баланс: {new_balance:.2f} коинов\n\n"
        f"⏳ Обработка 1-24 часа. Вы получите уведомление."
    )
    await call.answer()

    # Уведомить администратора
    import os
    admin_id = os.getenv("ADMIN_TG_ID")
    if admin_id:
        try:
            user = call.from_user
            await bot.send_message(
                int(admin_id),
                f"💸 <b>Новая заявка на вывод</b>\n"
                f"Пользователь: {user.full_name} (ID: {user_id})\n"
                f"Сумма: {coins:.2f} коинов = {rub:.2f} руб\n"
                f"Адрес: {data['wallet_address']} ({data['wallet_type']})"
            )
        except Exception:
            pass


@router.callback_query(WithdrawalStates.confirm, F.data == "cancel_withdrawal")
async def cancel_withdrawal(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("❌ Вывод отменён.")
    await call.answer()
