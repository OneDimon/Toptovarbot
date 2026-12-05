CREATE TABLE IF NOT EXISTS core_bot_login_requests (
    id UUID PRIMARY KEY,
    code VARCHAR(64) NOT NULL UNIQUE,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    user_id BIGINT,
    browser_token_hash VARCHAR(128) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    used_at TIMESTAMPTZ,
    CONSTRAINT chk_core_bot_login_status CHECK (status IN ('pending', 'confirmed', 'cancelled', 'expired'))
);

CREATE INDEX IF NOT EXISTS idx_core_bot_login_requests_code ON core_bot_login_requests (code);
CREATE INDEX IF NOT EXISTS idx_core_bot_login_requests_expires_at ON core_bot_login_requests (expires_at);
CREATE INDEX IF NOT EXISTS idx_core_bot_login_requests_status ON core_bot_login_requests (status);

ALTER TABLE users ADD COLUMN IF NOT EXISTS active_role VARCHAR(32);
ALTER TABLE users ADD COLUMN IF NOT EXISTS rights TEXT NOT NULL DEFAULT 'user';
ALTER TABLE users ADD COLUMN IF NOT EXISTS offerta BOOLEAN DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS tfone VARCHAR(100);
ALTER TABLE users ADD COLUMN IF NOT EXISTS city VARCHAR(100);
ALTER TABLE users ADD COLUMN IF NOT EXISTS name VARCHAR(100);
ALTER TABLE users ADD COLUMN IF NOT EXISTS subscription BOOLEAN;
ALTER TABLE users ADD COLUMN IF NOT EXISTS date_end_subscription TIMESTAMP WITHOUT TIME ZONE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS organization VARCHAR(100);
