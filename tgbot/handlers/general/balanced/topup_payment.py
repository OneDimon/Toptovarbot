"""Хендлер пополнения баланса через реальные платёжные методы.

Заменяет старый top_up.py (ввод числа без оплаты).
Поддерживает: Telegram Stars, Cryptomus, ЮKassa.
"""
from aiogram import Router, F, types, Bot
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from database.payment.coins_wallet import CoinsWalletDatabase as DB_wallet
from database.system.exchange_rates import ExchangeRateDatabase as DB_rate
from database.general.referral_program import ReferralDatabase as DB_ref

router = Router()

# Пакеты пополнения (рублей → коинов рассчитывается по курсу)
TOPUP_PACKAGES_RUB = [500, 1000, 3000, 5000, 10000]


async def _build_topup_menu(user_id: int) -> tuple[str, types.InlineKeyboardMarkup]:
    """Формирует текст и клавиатуру меню пополнения."""
    balance   = await DB_wallet.get_balance(user_id)
    rate      = await DB_rate.get_cny_rate()

    text = (
        f"💰 <b>Пополнение баланса</b>\n\n"
        f"Текущий баланс: <b>{balance:.2f} коинов</b>\n"
        f"Курс: 1 коин = 1 юань = <b>{rate:.2f} руб</b>\n\n"
        f"Выберите способ пополнения:"
    )
    builder = InlineKeyboardBuilder()
    builder.row(
        types.InlineKeyboardButton(text="⭐ Telegram Stars", callback_data="pay_method:stars"),
        types.InlineKeyboardButton(text="₿ Крипто (USDT)", callback_data="pay_method:crypto"),
    )
    builder.row(
        types.InlineKeyboardButton(text="🏦 СБП / Карта", callback_data="pay_method:yukassa"),
    )
    builder.row(
        types.InlineKeyboardButton(text="🏠 В главное меню", callback_data="main_menu"),
    )
    return text, builder.as_markup()


@router.callback_query(F.data == "top_up_balance")
async def topup_menu(call: types.CallbackQuery, state: FSMContext):
    text, markup = await _build_topup_menu(call.from_user.id)
    await call.message.answer(text, reply_markup=markup)
    await call.answer()


# ── Выбор суммы пополнения ────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("pay_method:"))
async def choose_amount(call: types.CallbackQuery, state: FSMContext):
    method = call.data.split(":")[1]
    await state.update_data(pay_method=method)
    rate = await DB_rate.get_cny_rate()

    builder = InlineKeyboardBuilder()
    for rub in TOPUP_PACKAGES_RUB:
        coins = round(rub / rate, 1)
        builder.row(types.InlineKeyboardButton(
            text=f"{rub:,} руб → {coins:.0f} коинов",
            callback_data=f"pay_amount:{rub}"
        ))
    builder.row(types.InlineKeyboardButton(
        text="✏️ Ввести сумму вручную",
        callback_data="pay_amount:custom"
    ))
    builder.row(types.InlineKeyboardButton(
        text="◀️ Назад", callback_data="top_up_balance"
    ))

    method_labels = {"stars": "⭐ Telegram Stars", "crypto": "₿ Cryptomus USDT", "yukassa": "🏦 СБП/Карта"}
    await call.message.answer(
        f"Выбран способ: <b>{method_labels.get(method, method)}</b>\n"
        f"Курс: 1 коин = {rate:.2f} руб\n\nВыберите сумму:",
        reply_markup=builder.as_markup()
    )
    await call.answer()


@router.callback_query(F.data.startswith("pay_amount:"))
async def process_amount(call: types.CallbackQuery, state: FSMContext, bot: Bot):
    amount_str = call.data.split(":")[1]
    data = await state.get_data()
    method = data.get("pay_method", "stars")

    if amount_str == "custom":
        await state.update_data(waiting_custom_amount=True)
        await call.message.answer(
            "✏️ Введите сумму в рублях (целое число, минимум 100):"
        )
        await call.answer()
        return

    rub_amount = float(amount_str)
    await _initiate_payment(call, state, bot, method, rub_amount)
    await call.answer()


@router.message(F.text.regexp(r"^\d+$"))
async def custom_amount_input(message: types.Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    if not data.get("waiting_custom_amount"):
        return

    rub_amount = float(message.text)
    if rub_amount < 100:
        await message.answer("❌ Минимальная сумма пополнения: 100 рублей")
        return

    method = data.get("pay_method", "stars")
    await state.update_data(waiting_custom_amount=False)
    await _initiate_payment(message, state, bot, method, rub_amount)


async def _initiate_payment(
    source: types.CallbackQuery | types.Message,
    state: FSMContext,
    bot: Bot,
    method: str,
    rub_amount: float,
):
    """Создать платёж в выбранной системе и отправить пользователю ссылку."""
    user_id = source.from_user.id
    rate  = await DB_rate.get_cny_rate()
    coins = round(rub_amount / rate, 2)
    send  = source.message.answer if isinstance(source, types.CallbackQuery) else source.answer

    if method == "stars":
        from modules.payment_service import create_stars_invoice
        coins_int = max(1, round(coins))
        link = await create_stars_invoice(user_id, coins_int, bot)
        if link:
            builder = InlineKeyboardBuilder()
            builder.row(types.InlineKeyboardButton(
                text=f"⭐ Оплатить {coins_int} Stars",
                url=link
            ))
            await send(
                f"⭐ <b>Оплата через Telegram Stars</b>\n\n"
                f"Сумма: {coins_int} Stars → {coins_int} коинов\n"
                f"Нажмите кнопку для оплаты:",
                reply_markup=builder.as_markup()
            )
        else:
            await send("❌ Ошибка создания инвойса Stars. Попробуйте другой способ.")

    elif method == "crypto":
        from modules.payment_service import create_cryptomus_invoice
        invoice = await create_cryptomus_invoice(user_id, rub_amount)
        if invoice:
            builder = InlineKeyboardBuilder()
            builder.row(types.InlineKeyboardButton(
                text=f"₿ Оплатить {invoice['usdt']} USDT",
                url=invoice["url"]
            ))
            await send(
                f"₿ <b>Оплата криптовалютой</b>\n\n"
                f"{rub_amount:.0f} руб = {invoice['usdt']} USDT = {coins:.0f} коинов\n"
                f"Ссылка действительна 1 час:",
                reply_markup=builder.as_markup()
            )
        else:
            await send(
                "❌ Cryptomus не настроен.\n"
                "Используйте Telegram Stars или обратитесь к поддержке."
            )

    elif method == "yukassa":
        from modules.payment_service import create_yukassa_payment
        from config_data.config import LINK_BOT
        payment = await create_yukassa_payment(user_id, rub_amount, LINK_BOT)
        if payment:
            builder = InlineKeyboardBuilder()
            builder.row(types.InlineKeyboardButton(
                text=f"🏦 Оплатить {rub_amount:.0f} руб",
                url=payment["url"]
            ))
            await send(
                f"🏦 <b>Оплата через СБП / Карта</b>\n\n"
                f"{rub_amount:.0f} руб → {coins:.0f} коинов\n"
                f"Нажмите для оплаты:",
                reply_markup=builder.as_markup()
            )
        else:
            await send(
                "❌ ЮKassa не настроена.\n"
                "Используйте Telegram Stars или Cryptomus."
            )


# ── Webhook: успешная оплата Stars ────────────────────────────────────────────

@router.pre_checkout_query()
async def pre_checkout(query: types.PreCheckoutQuery, bot: Bot):
    """Подтвердить pre-checkout для Stars."""
    await bot.answer_pre_checkout_query(query.id, ok=True)


@router.message(F.successful_payment)
async def stars_payment_success(message: types.Message, bot: Bot):
    """Зачислить коины после успешной оплаты Stars."""
    from modules.payment_service import process_stars_payment
    payment = message.successful_payment
    payload = payment.invoice_payload  # "topup_stars_{user_id}_{coins}"

    try:
        parts    = payload.split("_")
        user_id  = int(parts[2])
        coins    = int(parts[3])
    except Exception:
        await message.answer("⚠️ Ошибка обработки платежа. Обратитесь в поддержку.")
        return

    result = await process_stars_payment(
        user_id=user_id,
        coins=coins,
        payment_charge_id=payment.telegram_payment_charge_id,
    )

    if result.success:
        new_balance = await DB_wallet.get_balance(user_id)
        # Синхронизировать с referral.balance для обратной совместимости
        await DB_ref.update_balance(user_id, int(new_balance))

        await message.answer(
            f"✅ <b>Баланс пополнен!</b>\n\n"
            f"Зачислено: <b>{coins} коинов</b>\n"
            f"Текущий баланс: <b>{new_balance:.2f} коинов</b>\n\n"
            f"Курс: 1 коин = {result.yuan_rate:.2f} руб"
        )
    else:
        await message.answer("❌ Ошибка зачисления. Обратитесь в поддержку.")
