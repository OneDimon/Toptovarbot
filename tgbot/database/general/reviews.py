from database import base
from datetime import datetime
from typing import Optional


class ReviewsDatabase(base.BaseDatabase):
    """База отзывов и рейтингов участников.
    
    Универсальная — работает для любого интерфейса (ТГ, Mini App, сайт, API).
    Отзыв привязан к конкретному взаимодействию (interaction_ref),
    что делает его верифицированным и защищает от накрутки.
    """

    @staticmethod
    async def create_table():
        query = """CREATE TABLE IF NOT EXISTS user_reviews (
            ID              BIGSERIAL PRIMARY KEY NOT NULL,
            AUTHOR_ID       BIGINT NOT NULL,
            TARGET_ID       BIGINT NOT NULL,
            RATING          SMALLINT NOT NULL CHECK (RATING BETWEEN 1 AND 5),
            REVIEW_TEXT     TEXT,
            INTERACTION_TYPE VARCHAR(30) NOT NULL,
            INTERACTION_REF  BIGINT,
            TARGET_ROLE     VARCHAR(20) NOT NULL,
            IS_VERIFIED     BOOLEAN NOT NULL DEFAULT FALSE,
            CREATED_AT      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (AUTHOR_ID) REFERENCES users (USER_ID),
            FOREIGN KEY (TARGET_ID) REFERENCES users (USER_ID),
            UNIQUE (AUTHOR_ID, INTERACTION_TYPE, INTERACTION_REF)
        )"""
        await ReviewsDatabase.query_database(ReviewsDatabase(), query)

    @staticmethod
    async def create_rating_cache_table():
        query = """CREATE TABLE IF NOT EXISTS user_rating_cache (
            USER_ID         BIGINT PRIMARY KEY,
            AVG_RATING      NUMERIC(3,2) NOT NULL DEFAULT 0,
            TOTAL_REVIEWS   INT NOT NULL DEFAULT 0,
            POSITIVE_COUNT  INT NOT NULL DEFAULT 0,
            NEGATIVE_COUNT  INT NOT NULL DEFAULT 0,
            AS_SELLER_AVG   NUMERIC(3,2),
            AS_BUYER_AVG    NUMERIC(3,2),
            AS_LOADER_AVG   NUMERIC(3,2),
            UPDATED_AT      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (USER_ID) REFERENCES users (USER_ID)
        )"""
        await ReviewsDatabase.query_database(ReviewsDatabase(), query)

    # ── Создать отзыв ────────────────────────────────────────────────────────

    @staticmethod
    async def add_review(
        author_id: int,
        target_id: int,
        rating: int,
        text: str,
        interaction_type: str,
        interaction_ref: int,
        target_role: str,
        is_verified: bool = True,
    ) -> Optional[int]:
        """Добавить отзыв. Возвращает ID созданного отзыва или None если дубликат."""
        query = """
            INSERT INTO user_reviews
              (AUTHOR_ID, TARGET_ID, RATING, REVIEW_TEXT,
               INTERACTION_TYPE, INTERACTION_REF, TARGET_ROLE, IS_VERIFIED)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (AUTHOR_ID, INTERACTION_TYPE, INTERACTION_REF) DO NOTHING
            RETURNING ID
        """
        result = await ReviewsDatabase.query_database(
            ReviewsDatabase(), query,
            (author_id, target_id, rating, text,
             interaction_type, interaction_ref, target_role, is_verified)
        )
        if result:
            await ReviewsDatabase._recalculate_rating_cache(target_id)
            return result[0][0]
        return None

    # ── Проверка: можно ли оставить отзыв ────────────────────────────────────

    @staticmethod
    async def can_leave_review(
        author_id: int,
        interaction_type: str,
        interaction_ref: int,
    ) -> bool:
        """Проверяет что отзыв ещё не оставлен для данного взаимодействия."""
        query = """
            SELECT 1 FROM user_reviews
            WHERE AUTHOR_ID = %s
              AND INTERACTION_TYPE = %s
              AND INTERACTION_REF = %s
        """
        result = await ReviewsDatabase.query_database(
            ReviewsDatabase(), query,
            (author_id, interaction_type, interaction_ref)
        )
        return len(result) == 0

    # ── Получить отзывы о пользователе ───────────────────────────────────────

    @staticmethod
    async def get_reviews_about_user(
        target_id: int,
        role: Optional[str] = None,
        limit: int = 10,
        offset: int = 0,
    ) -> list:
        """Отзывы о пользователе. Верифицированные — первыми."""
        if role:
            query = """
                SELECT r.*, u.NAME as author_name
                FROM user_reviews r
                JOIN users u ON r.AUTHOR_ID = u.USER_ID
                WHERE r.TARGET_ID = %s AND r.TARGET_ROLE = %s
                ORDER BY r.IS_VERIFIED DESC, r.CREATED_AT DESC
                LIMIT %s OFFSET %s
            """
            return await ReviewsDatabase.query_database(
                ReviewsDatabase(), query,
                (target_id, role, limit, offset)
            )
        else:
            query = """
                SELECT r.*, u.NAME as author_name
                FROM user_reviews r
                JOIN users u ON r.AUTHOR_ID = u.USER_ID
                WHERE r.TARGET_ID = %s
                ORDER BY r.IS_VERIFIED DESC, r.CREATED_AT DESC
                LIMIT %s OFFSET %s
            """
            return await ReviewsDatabase.query_database(
                ReviewsDatabase(), query,
                (target_id, limit, offset)
            )

    # ── Получить кеш рейтинга ────────────────────────────────────────────────

    @staticmethod
    async def get_rating(user_id: int) -> Optional[dict]:
        """Кешированный рейтинг пользователя."""
        query = """SELECT * FROM user_rating_cache WHERE USER_ID = %s"""
        result = await ReviewsDatabase.query_database(
            ReviewsDatabase(), query, (user_id,)
        )
        return result[0] if result else None

    # ── Пересчёт кеша рейтинга ───────────────────────────────────────────────

    @staticmethod
    async def _recalculate_rating_cache(user_id: int):
        """Пересчитывает и сохраняет кеш рейтинга после нового отзыва."""
        query = """
            INSERT INTO user_rating_cache
              (USER_ID, AVG_RATING, TOTAL_REVIEWS, POSITIVE_COUNT, NEGATIVE_COUNT,
               AS_SELLER_AVG, AS_BUYER_AVG, AS_LOADER_AVG, UPDATED_AT)
            SELECT
              %s,
              ROUND(AVG(RATING)::numeric, 2),
              COUNT(*),
              COUNT(*) FILTER (WHERE RATING >= 4),
              COUNT(*) FILTER (WHERE RATING <= 2),
              ROUND(AVG(RATING) FILTER (WHERE TARGET_ROLE = 'seller')::numeric, 2),
              ROUND(AVG(RATING) FILTER (WHERE TARGET_ROLE = 'buyer')::numeric, 2),
              ROUND(AVG(RATING) FILTER (WHERE TARGET_ROLE = 'loader')::numeric, 2),
              NOW()
            FROM user_reviews
            WHERE TARGET_ID = %s
            ON CONFLICT (USER_ID) DO UPDATE SET
              AVG_RATING      = EXCLUDED.AVG_RATING,
              TOTAL_REVIEWS   = EXCLUDED.TOTAL_REVIEWS,
              POSITIVE_COUNT  = EXCLUDED.POSITIVE_COUNT,
              NEGATIVE_COUNT  = EXCLUDED.NEGATIVE_COUNT,
              AS_SELLER_AVG   = EXCLUDED.AS_SELLER_AVG,
              AS_BUYER_AVG    = EXCLUDED.AS_BUYER_AVG,
              AS_LOADER_AVG   = EXCLUDED.AS_LOADER_AVG,
              UPDATED_AT      = NOW()
        """
        await ReviewsDatabase.query_database(
            ReviewsDatabase(), query, (user_id, user_id)
        )

    # ── Утилиты для форматирования ────────────────────────────────────────────

    @staticmethod
    def format_stars(avg_rating: float) -> str:
        """Визуализация рейтинга: ⭐⭐⭐⭐☆ 4.2"""
        if not avg_rating:
            return "нет отзывов"
        full = int(avg_rating)
        empty = 5 - full
        return "⭐" * full + "☆" * empty + f"  {avg_rating:.1f}"

    @staticmethod
    def format_profile_rating(cache: dict) -> str:
        """Строка рейтинга для профиля пользователя."""
        if not cache or cache[2] == 0:  # total_reviews == 0
            return "📊 Отзывов пока нет — будьте первым!"
        avg = float(cache[1])
        total = cache[2]
        positive = cache[3]
        pct = int(positive / total * 100) if total > 0 else 0
        stars = ReviewsDatabase.format_stars(avg)
        return f"📊 Рейтинг: {stars}\n💬 Отзывов: {total} · {pct}% положительных"
