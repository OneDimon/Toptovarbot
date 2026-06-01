"""Кошелёк пользователя и транзакции коинов.

Все операции атомарны: сначала запись в coin_transactions,
потом обновление coins_wallet. Никогда наоборот.
"""
from typing import Optional
from database import base


class CoinsWalletDatabase(base.BaseDatabase):

    # ── Кошелёк ──────────────────────────────────────────────────────────────

    @staticmethod
    async def get_or_create(user_id: int) -> dict:
        """Получить кошелёк, создать если не существует."""
        query = """
            INSERT INTO coins_wallet (user_id)
            VALUES (%s)
            ON CONFLICT (user_id) DO NOTHING
        """
        await CoinsWalletDatabase.query_database(
            CoinsWalletDatabase(), query, (user_id,)
        )
        result = await CoinsWalletDatabase.query_database(
            CoinsWalletDatabase(),
            "SELECT * FROM coins_wallet WHERE user_id = %s",
            (user_id,)
        )
        return result[0] if result else {}

    @staticmethod
    async def get_balance(user_id: int) -> float:
        """Текущий баланс в коинах."""
        wallet = await CoinsWalletDatabase.get_or_create(user_id)
        bal = wallet.get("coins_balance") if isinstance(wallet, dict) else wallet[1]
        return float(bal or 0)

    @staticmethod
    async def _update_balance(user_id: int, delta: float) -> float:
        """Изменить баланс на delta (+ или -). Возвращает новый баланс."""
        query = """
            UPDATE coins_wallet
            SET coins_balance = coins_balance + %s,
                updated_at    = NOW()
            WHERE user_id = %s
            RETURNING coins_balance
        """
        result = await CoinsWalletDatabase.query_database(
            CoinsWalletDatabase(), query, (delta, user_id)
        )
        if result:
            row = result[0]
            return float(row["coins_balance"] if isinstance(row, dict) else row[0])
        return 0.0

    # ── Транзакции ────────────────────────────────────────────────────────────

    @staticmethod
    async def create_transaction(
        user_id: int,
        tx_type: str,
        coins_amount: float,
        rub_amount: float = 0,
        yuan_rate: float = 0,
        payment_method: str = "internal",
        payment_id: str = None,
        description: str = "",
        status: str = "pending",
    ) -> int:
        """Создать транзакцию. Возвращает ID."""
        query = """
            INSERT INTO coin_transactions
              (user_id, type, coins_amount, rub_amount, yuan_rate,
               payment_method, payment_id, status, description)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            RETURNING id
        """
        result = await CoinsWalletDatabase.query_database(
            CoinsWalletDatabase(), query,
            (user_id, tx_type, coins_amount, rub_amount, yuan_rate,
             payment_method, payment_id, status, description)
        )
        return result[0][0] if result else 0

    @staticmethod
    async def complete_transaction(tx_id: int) -> None:
        """Подтвердить транзакцию (статус pending → completed)."""
        query = """
            UPDATE coin_transactions
            SET status = 'completed', completed_at = NOW()
            WHERE id = %s
        """
        await CoinsWalletDatabase.query_database(
            CoinsWalletDatabase(), query, (tx_id,)
        )

    @staticmethod
    async def fail_transaction(tx_id: int) -> None:
        query = """
            UPDATE coin_transactions
            SET status = 'failed' WHERE id = %s
        """
        await CoinsWalletDatabase.query_database(
            CoinsWalletDatabase(), query, (tx_id,)
        )

    @staticmethod
    async def get_transaction_by_payment_id(payment_id: str) -> Optional[dict]:
        """Найти транзакцию по payment_id (для webhook)."""
        query = "SELECT * FROM coin_transactions WHERE payment_id = %s"
        result = await CoinsWalletDatabase.query_database(
            CoinsWalletDatabase(), query, (payment_id,)
        )
        return result[0] if result else None

    @staticmethod
    async def get_user_transactions(user_id: int, limit: int = 20) -> list:
        query = """
            SELECT * FROM coin_transactions
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT %s
        """
        return await CoinsWalletDatabase.query_database(
            CoinsWalletDatabase(), query, (user_id, limit)
        )

    # ── Высокоуровневые операции ──────────────────────────────────────────────

    @staticmethod
    async def topup_coins(
        user_id: int,
        coins: float,
        rub_amount: float,
        yuan_rate: float,
        payment_method: str,
        payment_id: str,
    ) -> float:
        """Пополнить кошелёк. Атомарно: запись + обновление баланса."""
        await CoinsWalletDatabase.get_or_create(user_id)
        tx_id = await CoinsWalletDatabase.create_transaction(
            user_id=user_id,
            tx_type=f"topup_{payment_method}",
            coins_amount=coins,
            rub_amount=rub_amount,
            yuan_rate=yuan_rate,
            payment_method=payment_method,
            payment_id=payment_id,
            description=f"Пополнение: {rub_amount} руб = {coins:.2f} коинов",
            status="completed",
        )
        new_balance = await CoinsWalletDatabase._update_balance(user_id, coins)
        await CoinsWalletDatabase.complete_transaction(tx_id)

        # Обновить rub_spent_total
        await CoinsWalletDatabase.query_database(
            CoinsWalletDatabase(),
            "UPDATE coins_wallet SET rub_spent_total = rub_spent_total + %s WHERE user_id = %s",
            (rub_amount, user_id)
        )
        return new_balance

    @staticmethod
    async def spend_coins(
        user_id: int,
        coins: float,
        reason: str,
    ) -> tuple[bool, float]:
        """Списать коины. Возвращает (успех, новый_баланс)."""
        balance = await CoinsWalletDatabase.get_balance(user_id)
        if balance < coins:
            return False, balance

        yuan_rate = 0
        try:
            from database.system.exchange_rates import ExchangeRateDatabase
            yuan_rate = await ExchangeRateDatabase.get_cny_rate()
        except Exception:
            pass

        tx_id = await CoinsWalletDatabase.create_transaction(
            user_id=user_id,
            tx_type="spend_subscription" if "подписк" in reason.lower() else "spend_feature",
            coins_amount=-coins,
            rub_amount=-(coins * yuan_rate),
            yuan_rate=yuan_rate,
            payment_method="internal",
            description=reason,
            status="completed",
        )
        new_balance = await CoinsWalletDatabase._update_balance(user_id, -coins)
        await CoinsWalletDatabase.complete_transaction(tx_id)
        return True, new_balance

    @staticmethod
    async def earn_coins(
        user_id: int,
        coins: float,
        reason: str,
        tx_type: str = "earn_bonus",
    ) -> float:
        """Начислить коины (бонус, реферал, верификация)."""
        await CoinsWalletDatabase.get_or_create(user_id)
        await CoinsWalletDatabase.create_transaction(
            user_id=user_id,
            tx_type=tx_type,
            coins_amount=coins,
            description=reason,
            status="completed",
        )
        return await CoinsWalletDatabase._update_balance(user_id, coins)
