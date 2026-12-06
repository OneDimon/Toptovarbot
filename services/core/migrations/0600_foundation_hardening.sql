ALTER TABLE core_idempotency
    ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '24 hours');

CREATE INDEX IF NOT EXISTS idx_core_idempotency_expires_at ON core_idempotency (expires_at);

ALTER TABLE core_outbox
    ADD COLUMN IF NOT EXISTS last_error TEXT,
    ADD COLUMN IF NOT EXISTS max_attempts INTEGER NOT NULL DEFAULT 5;

ALTER TABLE product
    ALTER COLUMN description DROP NOT NULL,
    ALTER COLUMN category DROP NOT NULL,
    ALTER COLUMN category_two DROP NOT NULL,
    ALTER COLUMN price DROP NOT NULL,
    ALTER COLUMN photo DROP NOT NULL,
    ALTER COLUMN date_publication DROP NOT NULL;

ALTER TABLE categories_search
    DROP CONSTRAINT IF EXISTS categories_search_category_fkey;
