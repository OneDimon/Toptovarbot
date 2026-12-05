ALTER TABLE product ADD COLUMN IF NOT EXISTS description TEXT;
ALTER TABLE product ADD COLUMN IF NOT EXISTS publication_status VARCHAR(32) NOT NULL DEFAULT 'saved';
ALTER TABLE product ADD COLUMN IF NOT EXISTS delivery_error TEXT;
ALTER TABLE product ADD COLUMN IF NOT EXISTS outbox_event_id BIGINT;
ALTER TABLE product ADD COLUMN IF NOT EXISTS published_at TIMESTAMPTZ;
ALTER TABLE product ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
ALTER TABLE product ADD COLUMN IF NOT EXISTS date_publication DATE DEFAULT CURRENT_DATE;

CREATE INDEX IF NOT EXISTS idx_product_user_date ON product (user_id, date_publication);
CREATE INDEX IF NOT EXISTS idx_product_publication_status ON product (publication_status);

ALTER TABLE core_outbox ADD COLUMN IF NOT EXISTS last_error TEXT;
