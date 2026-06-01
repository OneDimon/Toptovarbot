-- ============================================================
-- Система верификации продавцов через QR-код
-- ============================================================

-- 1. Добавить поля верификации в таблицу location
ALTER TABLE location
  ADD COLUMN IF NOT EXISTS verified            BOOLEAN   NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS verified_at         TIMESTAMP,
  ADD COLUMN IF NOT EXISTS qr_token            VARCHAR(100) UNIQUE,
  ADD COLUMN IF NOT EXISTS qr_token_expires_at TIMESTAMP,
  ADD COLUMN IF NOT EXISTS checked             BOOLEAN   NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS checked_at          TIMESTAMP;

-- 2. Таблица заданий на верификацию
CREATE TABLE IF NOT EXISTS verification_tasks (
    id              BIGSERIAL PRIMARY KEY,
    seller_id       BIGINT NOT NULL REFERENCES users(USER_ID),
    verifier_id     BIGINT REFERENCES users(USER_ID),   -- кто взял задание
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    -- pending | taken | confirmed | rejected | expired
    taken_at        TIMESTAMP,
    confirmed_at    TIMESTAMP,
    contacts_matched INT NOT NULL DEFAULT 0,  -- кол-во совпавших контактов
    location_photo  VARCHAR(200),             -- фото места от верификатора
    bonus_paid      BOOLEAN NOT NULL DEFAULT FALSE,
    bonus_amount    INT NOT NULL DEFAULT 5,   -- коинов за верификацию
    created_at      TIMESTAMP DEFAULT NOW(),
    expires_at      TIMESTAMP DEFAULT NOW() + INTERVAL '72 hours',
    UNIQUE (seller_id, status)  -- только одно активное задание на продавца
);

-- 3. Таблица проверки контактов в рамках задания
CREATE TABLE IF NOT EXISTS verification_contact_checks (
    id              BIGSERIAL PRIMARY KEY,
    task_id         BIGINT NOT NULL REFERENCES verification_tasks(id) ON DELETE CASCADE,
    contact_type    VARCHAR(30) NOT NULL,   -- telegram | whatsapplink | adminvklink
    expected_value  TEXT NOT NULL,          -- значение из БД
    submitted_value TEXT,                   -- что ввёл верификатор
    is_match        BOOLEAN NOT NULL DEFAULT FALSE,
    checked_at      TIMESTAMP DEFAULT NOW()
);

-- Индексы для быстрого поиска
CREATE INDEX IF NOT EXISTS idx_vtasks_status    ON verification_tasks(status);
CREATE INDEX IF NOT EXISTS idx_vtasks_seller    ON verification_tasks(seller_id);
CREATE INDEX IF NOT EXISTS idx_vtasks_verifier  ON verification_tasks(verifier_id);
CREATE INDEX IF NOT EXISTS idx_vtasks_expires   ON verification_tasks(expires_at);
