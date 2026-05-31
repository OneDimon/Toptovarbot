-- Migration: user_reviews и user_rating_cache — система отзывов и рейтингов

CREATE TABLE IF NOT EXISTS user_reviews (
    ID              BIGSERIAL PRIMARY KEY NOT NULL,
    AUTHOR_ID       BIGINT NOT NULL,
    TARGET_ID       BIGINT NOT NULL,
    RATING          SMALLINT NOT NULL CHECK (RATING BETWEEN 1 AND 5),
    REVIEW_TEXT     TEXT,

    -- Контекст взаимодействия (защита от накрутки)
    INTERACTION_TYPE VARCHAR(30) NOT NULL,
    -- Варианты: seller_response | delivery_done | buyer_selected
    INTERACTION_REF  BIGINT,
    -- ID записи: request_response_seller.id | delivery_order.id

    -- Роль рецензируемого пользователя в данном взаимодействии
    TARGET_ROLE     VARCHAR(20) NOT NULL,
    -- seller | buyer | loader

    IS_VERIFIED     BOOLEAN NOT NULL DEFAULT FALSE,
    -- TRUE = отзыв привязан к реальному подтверждённому взаимодействию

    CREATED_AT      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (AUTHOR_ID) REFERENCES users (USER_ID),
    FOREIGN KEY (TARGET_ID) REFERENCES users (USER_ID),

    -- Один пользователь — один отзыв на одно взаимодействие
    UNIQUE (AUTHOR_ID, INTERACTION_TYPE, INTERACTION_REF)
);

-- Индексы для быстрой выборки отзывов о пользователе
CREATE INDEX IF NOT EXISTS idx_reviews_target   ON user_reviews (TARGET_ID);
CREATE INDEX IF NOT EXISTS idx_reviews_author   ON user_reviews (AUTHOR_ID);
CREATE INDEX IF NOT EXISTS idx_reviews_verified ON user_reviews (IS_VERIFIED);

-- Кеш рейтинга (пересчитывается при каждом новом отзыве)
CREATE TABLE IF NOT EXISTS user_rating_cache (
    USER_ID         BIGINT PRIMARY KEY,
    AVG_RATING      NUMERIC(3,2) NOT NULL DEFAULT 0,
    TOTAL_REVIEWS   INT NOT NULL DEFAULT 0,
    POSITIVE_COUNT  INT NOT NULL DEFAULT 0,   -- отзывы 4-5 звёзд
    NEGATIVE_COUNT  INT NOT NULL DEFAULT 0,   -- отзывы 1-2 звезды
    AS_SELLER_AVG   NUMERIC(3,2),             -- средний рейтинг как продавец
    AS_BUYER_AVG    NUMERIC(3,2),             -- средний рейтинг как покупатель
    AS_LOADER_AVG   NUMERIC(3,2),             -- средний рейтинг как грузчик
    UPDATED_AT      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (USER_ID) REFERENCES users (USER_ID)
);
