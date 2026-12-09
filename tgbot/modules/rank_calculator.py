"""RankCalculator — ежемесячный пересчёт статусов реферальной программы.

Запускается APScheduler 15-го числа каждого месяца в 00:01.
Логика максимально приближена к Coral Club:
  - ЛО/ГО/СОП из таблицы referral
  - Пороги статусов из таблицы rank_config (настраивается без деплоя)
  - Скидки начисляются на баланс в коинах
  - Директор получает разницу ГО с лучшим нижестоящим
  - Деактивация сети при 12 мес без ЛО
"""
import logging
from datetime import datetime, timedelta
from database.general.referral_program import ReferralDatabase as DB_ref
from database.system.rank_config import RankConfigDatabase as DB_rank
from database.general.history_transaction import HistoryTransactionDatabase as DB_history

logger = logging.getLogger(__name__)


class RankCalculator:

    async def run_monthly_calculation(self):
        """Точка входа — запускается планировщиком 15-го числа."""
        logger.info(f"[RankCalculator] Старт ежемесячного пересчёта: {datetime.now()}")
        ranks = await DB_rank.get_all_ranks()
        rank_map = {r[0]: r for r in ranks}  # rank_name → tuple

        all_users = await DB_ref.get_all_users_in_referral()
        processed = 0

        for user in all_users:
            try:
                await self._process_user(user, rank_map)
                processed += 1
            except Exception as e:
                logger.error(f"[RankCalculator] Ошибка для user_id={user[1]}: {e}")

        logger.info(f"[RankCalculator] Завершено. Обработано: {processed}/{len(all_users)}")

    async def _process_user(self, user: tuple, rank_map: dict):
        """Пересчёт статуса и бонусов одного участника."""
        user_id   = user[1]   # USER_ID
        lo        = user[4] or 0   # POINTS  (личный объём за месяц)
        go        = user[5] or 0   # GROUP_POINTS
        sop       = user[6] or 0   # SOP (накопительный)
        balance   = user[9] or 0   # BALANCE
        cur_rank  = user[7] or "ASSISTANT"  # STATUS

        # 1. Определить новый статус по НСО + ЛО
        new_rank = await self._calculate_new_rank(sop, lo, go, rank_map)

        # 2. Начислить бонус (скидки с ЛО и ГО)
        bonus = await self._calculate_bonus(lo, go, new_rank, user_id, rank_map)
        new_balance = balance + bonus

        # 3. Директор: начислить разницу ГО с лучшим нижестоящим
        if new_rank == "DIRECTOR":
            director_bonus = await self._calculate_director_go_diff(user_id, go, rank_map)
            new_balance += director_bonus
            if director_bonus > 0:
                await DB_history.set_history_transaction(
                    user_id, director_bonus,
                    f"Бонус директора (разница ГО): +{director_bonus} коинов"
                )

        # 4. Записать транзакцию бонуса
        if bonus > 0:
            await DB_history.set_history_transaction(
                user_id, bonus,
                f"Ежемесячный бонус {new_rank}: ЛО {lo} + ГО {go} = +{bonus} коинов"
            )

        # 5. Обновить данные в referral
        await DB_ref.update_after_monthly_calc(
            user_id=user_id,
            new_status=new_rank,
            last_status=cur_rank,
            potential_status=new_rank,
            new_balance=new_balance,
        )

        logger.info(
            f"[RankCalculator] user={user_id} "
            f"{cur_rank}→{new_rank} бонус={bonus} баланс={new_balance}"
        )

    async def _calculate_new_rank(
        self, sop: int, lo: int, go: int, rank_map: dict
    ) -> str:
        """Определяет статус по НСО + ЛО + ЛГО."""
        best = "ASSISTANT"
        for rank_name, cfg in rank_map.items():
            # cfg: (rank_name, min_nso, min_lo, min_lgo, disc_lo, disc_go_min, disc_go_max, sub_cost, sort)
            if sop >= cfg[1] and lo >= cfg[2] and go >= cfg[3]:
                if cfg[8] > rank_map.get(best, (None,)*9)[8]:
                    best = rank_name
        return best

    async def _calculate_bonus(
        self, lo: int, go: int, rank_name: str, user_id: int, rank_map: dict
    ) -> int:
        """Начисляет бонус: % с ЛО + % с ГО."""
        if rank_name not in rank_map or rank_name == "ASSISTANT":
            return 0
        cfg = rank_map[rank_name]
        disc_lo  = float(cfg[4])  # discount_lo_pct
        disc_go  = float(cfg[5])  # discount_go_min_pct (базовый)

        bonus_lo = int(lo * disc_lo / 100)
        bonus_go = int(go * disc_go / 100)
        return bonus_lo + bonus_go

    async def _calculate_director_go_diff(
        self, director_id: int, director_go: int, rank_map: dict
    ) -> int:
        """Директор получает разницу % ГО с лучшим нижестоящим директором.
        
        Логика Coral Club: директор_ГО% - лучший_нижестоящий_ГО% × ГО_нижестоящего.
        """
        children = await DB_ref.get_direct_referrals(director_id)
        if not children:
            return 0

        max_child_go_pct = 0.0
        max_child_go = 0
        for child in children:
            child_rank = child[7] or "ASSISTANT"
            if child_rank in rank_map:
                child_pct = float(rank_map[child_rank][6])  # discount_go_max_pct
                child_go  = child[5] or 0
                if child_pct > max_child_go_pct:
                    max_child_go_pct = child_pct
                    max_child_go = child_go

        director_go_pct = float(rank_map["DIRECTOR"][6])  # 20%
        diff_pct = director_go_pct - max_child_go_pct
        if diff_pct <= 0:
            return 0

        # Директор получает разницу % от оборота нижестоящего
        return int(max_child_go * diff_pct / 100)


# ── Планировщик ──────────────────────────────────────────────────────────────

async def setup_rank_scheduler(scheduler):
    """Подключить планировщик к APScheduler.
    
    Вызывать из main.py при старте бота:
        from modules.rank_calculator import setup_rank_scheduler
        await setup_rank_scheduler(scheduler)
    """
    calculator = RankCalculator()
    scheduler.add_job(
        calculator.run_monthly_calculation,
        trigger="cron",
        day=15,
        hour=0,
        minute=1,
        id="monthly_rank_calculation",
        replace_existing=True,
    )
    logger.info("[RankCalculator] Планировщик зарегистрирован: каждое 15-е число в 00:01")
