-- ============================================================
-- Платёжный узел OptTovar
-- 1 коин = 1 юань = курс ЦБ РФ на момент операции
-- ============================================================

-- 1. Кошелёк пользователя (коины)
CREATE TABLE IF NOT EXISTS coins_wallet (
    user_id         BIGINT PRIMARY KEY REFERENCES users(USER_ID),
    coins_balance   NUMERIC(12,4) NOT NULL DEFAULT 0,
    rub_spent_total NUMERIC(12,2) NOT NULL DEFAULT 0,
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW()
);

-- 2. Курсы валют (кеш TTL 1 час)
CREATE TABLE IF NOT EXISTS exchange_rates (
    currency        VARCHAR(10) PRIMARY KEY,  -- CNY, USD, EUR
    rate_to_rub     NUMERIC(12,4) NOT NULL,   -- курс к рублю
    source          VARCHAR(50)  DEFAULT 'cbr.ru',
    fetched_at      TIMESTAMP    DEFAULT NOW()
);

-- Начальный курс (обновляется каждый час)
INSERT INTO exchange_rates (currency, rate_to_rub) VALUES ('CNY', 12.50)
ON CONFLICT (currency) DO NOTHING;

-- 3. Транзакции коинов (полный аудит)
CREATE TABLE IF NOT EXISTS coin_transactions (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES users(USER_ID),
    type            VARCHAR(30) NOT NULL,
    -- topup_stars | topup_crypto | topup_p2p | topup_yukassa
    -- spend_subscription | spend_feature
    -- earn_referral | earn_verification | earn_bonus
    -- withdraw
    coins_amount    NUMERIC(12,4) NOT NULL,  -- + пополнение, - списание
    rub_amount      NUMERIC(12,2),           -- рублёвый эквивалент
    yuan_rate       NUMERIC(12,4),           -- курс CNY/RUB на момент
    payment_method  VARCHAR(30),             -- stars|cryptomus|p2p|yukassa|internal
    payment_id      VARCHAR(200),            -- ID транзакции в платёжной системе
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    -- pending | completed | failed | refunded
    description     TEXT,
    metadata        JSONB,                   -- доп. данные (invoice_id, hash и т.д.)
    created_at      TIMESTAMP DEFAULT NOW(),
    completed_at    TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_coin_tx_user    ON coin_transactions(user_id);
CREATE INDEX IF NOT EXISTS idx_coin_tx_status  ON coin_transactions(status);
CREATE INDEX IF NOT EXISTS idx_coin_tx_payment ON coin_transactions(payment_id);
CREATE INDEX IF NOT EXISTS idx_coin_tx_method  ON coin_transactions(payment_method);

-- 4. Заявки на вывод (ручное подтверждение в MVP)
CREATE TABLE IF NOT EXISTS withdrawal_requests (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES users(USER_ID),
    coins_amount    NUMERIC(12,4) NOT NULL,
    rub_amount      NUMERIC(12,2) NOT NULL,
    yuan_rate       NUMERIC(12,4) NOT NULL,
    wallet_address  TEXT NOT NULL,           -- крипто-адрес или реквизиты
    wallet_type     VARCHAR(30) NOT NULL,    -- usdt_trc20|usdt_erc20|btc|bank_card
    status          VARCHAR(20) DEFAULT 'pending',
    -- pending | approved | rejected | completed
    admin_comment   TEXT,
    created_at      TIMESTAMP DEFAULT NOW(),
    processed_at    TIMESTAMP
);
