"""Курсы валют — кеш ЦБ РФ с TTL 1 час.

Курс фиксируется в каждой транзакции — для аудита.
1 коин = 1 юань (CNY) = exchange_rates.rate_to_rub рублей.
"""
import httpx
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from database import base


class ExchangeRateDatabase(base.BaseDatabase):

    CBR_URL = "https://www.cbr.ru/scripts/XML_daily.asp"
    CACHE_TTL_MINUTES = 60

    @staticmethod
    async def get_cny_rate() -> float:
        """Получить курс CNY/RUB. Обновляет кеш если TTL истёк."""
        cached = await ExchangeRateDatabase._get_cached_rate("CNY")
        if cached:
            return float(cached)
        rate = await ExchangeRateDatabase._fetch_from_cbr("CNY")
        if rate:
            await ExchangeRateDatabase._save_rate("CNY", rate)
            return rate
        return 12.50  # фоллбек если ЦБ недоступен

    @staticmethod
    async def _get_cached_rate(currency: str):
        """Вернуть кешированный курс если TTL не истёк."""
        query = """
            SELECT rate_to_rub FROM exchange_rates
            WHERE currency = %s
              AND fetched_at > NOW() - INTERVAL '60 minutes'
        """
        result = await ExchangeRateDatabase.query_database(
            ExchangeRateDatabase(), query, (currency,)
        )
        if result:
            row = result[0]
            return row["rate_to_rub"] if isinstance(row, dict) else row[0]
        return None

    @staticmethod
    async def _fetch_from_cbr(currency: str) -> float | None:
        """Запросить курс у ЦБ РФ через XML API."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(ExchangeRateDatabase.CBR_URL)
                resp.raise_for_status()
            root = ET.fromstring(resp.text)
            for valute in root.findall("Valute"):
                char_code = valute.findtext("CharCode", "")
                if char_code == currency:
                    nominal = int(valute.findtext("Nominal", "1"))
                    value_str = valute.findtext("Value", "0").replace(",", ".")
                    return round(float(value_str) / nominal, 4)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"[ExchangeRate] ЦБ РФ недоступен: {e}")
        return None

    @staticmethod
    async def _save_rate(currency: str, rate: float) -> None:
        query = """
            INSERT INTO exchange_rates (currency, rate_to_rub, fetched_at)
            VALUES (%s, %s, NOW())
            ON CONFLICT (currency) DO UPDATE
              SET rate_to_rub = EXCLUDED.rate_to_rub,
                  fetched_at  = NOW()
        """
        await ExchangeRateDatabase.query_database(
            ExchangeRateDatabase(), query, (currency, rate)
        )

    @staticmethod
    async def rub_to_coins(rub_amount: float) -> tuple[float, float]:
        """Конвертировать рубли в коины. Возвращает (coins, rate)."""
        rate = await ExchangeRateDatabase.get_cny_rate()
        coins = round(rub_amount / rate, 4)
        return coins, rate

    @staticmethod
    async def coins_to_rub(coins: float) -> tuple[float, float]:
        """Конвертировать коины в рубли. Возвращает (rub, rate)."""
        rate = await ExchangeRateDatabase.get_cny_rate()
        rub = round(coins * rate, 2)
        return rub, rate
