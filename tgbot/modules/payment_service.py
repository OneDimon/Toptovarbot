"""Сервис приёма платежей OptTovar.

Поддерживаемые методы:
  1. Telegram Stars  — встроенная валюта TG, нулевая интеграция
  2. Cryptomus       — USDT/BTC/ETH, Python SDK
  3. P2P СБП-шлюз   — заглушка, подключается через конфиг
  4. ЮKassa          — при наличии ИП/ООО

Все методы возвращают единый формат:
  PaymentResult(success, payment_id, coins, rub_amount, method)
"""
import logging
from dataclasses import dataclass
from typing import Optional
from database.payment.coins_wallet import CoinsWalletDatabase as DB_wallet
from database.system.exchange_rates import ExchangeRateDatabase as DB_rate

logger = logging.getLogger(__name__)


@dataclass
class PaymentResult:
    success: bool
    payment_id: str
    coins: float
    rub_amount: float
    yuan_rate: float
    method: str
    error: Optional[str] = None


# ── Telegram Stars ────────────────────────────────────────────────────────────

# Курс: 1 Star ≈ 0.013 USD ≈ 1.17 руб (по данным Telegram)
# Мы устанавливаем: 1 Star = 1 коин для простоты (можно настроить)
STARS_PER_COIN = 1  # Stars за 1 коин

async def create_stars_invoice(
    user_id: int,
    coins: int,
    bot,
) -> Optional[str]:
    """Создать инвойс Telegram Stars. Возвращает invoice_link."""
    from aiogram.types import LabeledPrice
    try:
        prices = [LabeledPrice(
            label=f"OptTovar: {coins} коинов",
            amount=coins * STARS_PER_COIN  # количество Stars
        )]
        link = await bot.create_invoice_link(
            title=f"Пополнение {coins} коинов",
            description=f"1 коин = 1 юань по курсу ЦБ РФ",
            payload=f"topup_stars_{user_id}_{coins}",
            currency="XTR",  # Telegram Stars
            prices=prices,
        )
        return link
    except Exception as e:
        logger.error(f"[Stars] Ошибка создания инвойса: {e}")
        return None


async def process_stars_payment(
    user_id: int,
    coins: int,
    payment_charge_id: str,
) -> PaymentResult:
    """Обработать успешный платёж Stars (из successful_payment webhook)."""
    rate = await DB_rate.get_cny_rate()
    rub = round(coins * rate, 2)
    try:
        new_balance = await DB_wallet.topup_coins(
            user_id=user_id,
            coins=coins,
            rub_amount=rub,
            yuan_rate=rate,
            payment_method="stars",
            payment_id=payment_charge_id,
        )
        logger.info(f"[Stars] user={user_id} +{coins} коинов, balance={new_balance}")
        return PaymentResult(True, payment_charge_id, coins, rub, rate, "stars")
    except Exception as e:
        logger.error(f"[Stars] Ошибка обработки: {e}")
        return PaymentResult(False, "", 0, 0, 0, "stars", str(e))


# ── Cryptomus ─────────────────────────────────────────────────────────────────

async def create_cryptomus_invoice(
    user_id: int,
    rub_amount: float,
) -> Optional[dict]:
    """Создать крипто-инвойс через Cryptomus API.
    
    Требует в .env:
      CRYPTOMUS_API_KEY=...
      CRYPTOMUS_MERCHANT_ID=...
    
    Возвращает {"url": ..., "order_id": ..., "coins": ...}
    """
    import os, httpx, hashlib, json

    api_key     = os.getenv("CRYPTOMUS_API_KEY", "")
    merchant_id = os.getenv("CRYPTOMUS_MERCHANT_ID", "")

    if not api_key or not merchant_id:
        logger.warning("[Cryptomus] API ключи не настроены")
        return None

    rate = await DB_rate.get_cny_rate()
    coins = round(rub_amount / rate, 4)
    # Cryptomus работает в USDT, 1 USDT ≈ 90 руб
    usdt_rate = float(os.getenv("USDT_RUB_RATE", "90"))
    usdt_amount = round(rub_amount / usdt_rate, 2)

    order_id = f"opttovar_{user_id}_{int(rub_amount)}_{int(__import__('time').time())}"
    payload = {
        "amount":   str(usdt_amount),
        "currency": "USDT",
        "order_id": order_id,
        "url_callback": os.getenv("CRYPTOMUS_WEBHOOK_URL", ""),
        "url_return":   os.getenv("LINK_BOT", ""),
        "lifetime":     3600,
        "additional_data": json.dumps({"user_id": user_id, "coins": coins, "rub": rub_amount}),
    }

    # Подпись: MD5(base64(payload) + api_key)
    import base64 as b64
    body_b64 = b64.b64encode(json.dumps(payload).encode()).decode()
    sign = hashlib.md5(f"{body_b64}{api_key}".encode()).hexdigest()

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                "https://api.cryptomus.com/v1/payment",
                json=payload,
                headers={"merchant": merchant_id, "sign": sign},
            )
        data = resp.json()
        if data.get("state") == 0:
            result = data["result"]
            return {
                "url":      result["url"],
                "order_id": order_id,
                "coins":    coins,
                "usdt":     usdt_amount,
                "rub":      rub_amount,
            }
    except Exception as e:
        logger.error(f"[Cryptomus] Ошибка создания инвойса: {e}")
    return None


async def process_cryptomus_webhook(webhook_data: dict) -> Optional[PaymentResult]:
    """Обработать webhook от Cryptomus.
    
    Вызывается из PHP-файла ajax_bot_tovar/webhook_cryptomus.php
    или напрямую если есть FastAPI.
    """
    import json
    if webhook_data.get("payment_status") not in ("paid", "paid_over"):
        return None

    order_id    = webhook_data.get("order_id", "")
    payment_id  = webhook_data.get("uuid", "")
    add_data_str = webhook_data.get("additional_data", "{}")

    try:
        add_data = json.loads(add_data_str)
        user_id  = int(add_data["user_id"])
        coins    = float(add_data["coins"])
        rub      = float(add_data["rub"])
    except Exception as e:
        logger.error(f"[Cryptomus] Ошибка парсинга webhook: {e}")
        return None

    # Проверка дублей
    existing = await DB_wallet.get_transaction_by_payment_id(payment_id)
    if existing:
        logger.info(f"[Cryptomus] Дубликат webhook {payment_id}, игнорируем")
        return None

    rate = await DB_rate.get_cny_rate()
    await DB_wallet.topup_coins(
        user_id=user_id, coins=coins, rub_amount=rub,
        yuan_rate=rate, payment_method="cryptomus", payment_id=payment_id,
    )
    logger.info(f"[Cryptomus] user={user_id} +{coins} коинов")
    return PaymentResult(True, payment_id, coins, rub, rate, "cryptomus")


# ── ЮKassa ────────────────────────────────────────────────────────────────────

async def create_yukassa_payment(
    user_id: int,
    rub_amount: float,
    return_url: str,
) -> Optional[dict]:
    """Создать платёж ЮKassa (карта / СБП).
    
    Требует в .env:
      YUKASSA_SHOP_ID=...
      YUKASSA_SECRET_KEY=...
    """
    import os, httpx, uuid

    shop_id    = os.getenv("YUKASSA_SHOP_ID", "")
    secret_key = os.getenv("YUKASSA_SECRET_KEY", "")
    if not shop_id or not secret_key:
        return None

    rate  = await DB_rate.get_cny_rate()
    coins = round(rub_amount / rate, 4)
    idempotency_key = str(uuid.uuid4())

    payload = {
        "amount":       {"value": str(rub_amount), "currency": "RUB"},
        "payment_method_data": {"type": "sbp"},
        "confirmation": {"type": "redirect", "return_url": return_url},
        "capture":      True,
        "description":  f"OptTovar: {coins:.0f} коинов для user {user_id}",
        "metadata":     {"user_id": str(user_id), "coins": str(coins)},
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                "https://api.yookassa.ru/v3/payments",
                json=payload,
                auth=(shop_id, secret_key),
                headers={"Idempotence-Key": idempotency_key},
            )
        data = resp.json()
        if data.get("status") in ("pending", "succeeded"):
            return {
                "payment_id": data["id"],
                "url": data["confirmation"]["confirmation_url"],
                "coins": coins,
                "rub": rub_amount,
            }
    except Exception as e:
        logger.error(f"[YuKassa] Ошибка создания платежа: {e}")
    return None
