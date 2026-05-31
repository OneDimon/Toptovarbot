from database import base


class RankConfigDatabase(base.BaseDatabase):
    """Конфигурация статусов реферальной программы.
    
    Все пороги и проценты хранятся в БД — изменить условия статусов
    можно без деплоя, просто обновив строку в rank_config.
    """

    @staticmethod
    async def create_table():
        query = """CREATE TABLE IF NOT EXISTS rank_config (
            rank_name           VARCHAR(50) PRIMARY KEY,
            min_nso             BIGINT NOT NULL DEFAULT 0,
            min_lo_month        BIGINT NOT NULL DEFAULT 0,
            min_lgo_month       BIGINT NOT NULL DEFAULT 0,
            discount_lo_pct     NUMERIC(5,2) NOT NULL DEFAULT 0,
            discount_go_min_pct NUMERIC(5,2) NOT NULL DEFAULT 0,
            discount_go_max_pct NUMERIC(5,2) NOT NULL DEFAULT 0,
            subscription_cost   BIGINT NOT NULL DEFAULT 0,
            sort_order          INT NOT NULL DEFAULT 0
        )"""
        await RankConfigDatabase.query_database(RankConfigDatabase(), query)

    @staticmethod
    async def get_all_ranks() -> list:
        """Все статусы, отсортированные по уровню."""
        query = """SELECT * FROM rank_config ORDER BY sort_order ASC"""
        return await RankConfigDatabase.query_database(RankConfigDatabase(), query)

    @staticmethod
    async def get_rank(rank_name: str) -> dict | None:
        """Конфиг конкретного статуса."""
        query = """SELECT * FROM rank_config WHERE rank_name = %s"""
        result = await RankConfigDatabase.query_database(
            RankConfigDatabase(), query, (rank_name,)
        )
        return result[0] if result else None

    @staticmethod
    async def get_subscription_cost(rank_name: str) -> int:
        """Стоимость подписки для данного статуса в коинах."""
        rank = await RankConfigDatabase.get_rank(rank_name)
        if not rank:
            return 20  # дефолт — STAR_1
        return int(rank[7])  # subscription_cost

    @staticmethod
    async def get_next_rank(current_rank: str) -> dict | None:
        """Следующий статус после текущего."""
        current = await RankConfigDatabase.get_rank(current_rank)
        if not current:
            return None
        query = """SELECT * FROM rank_config 
                   WHERE sort_order > %s 
                   ORDER BY sort_order ASC LIMIT 1"""
        result = await RankConfigDatabase.query_database(
            RankConfigDatabase(), query, (current[8],)
        )
        return result[0] if result else None
