CREATE TABLE IF NOT EXISTS core_activity_events (
    id BIGSERIAL PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    event_category VARCHAR(32) NOT NULL,
    event_name VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL,
    actor_user_id BIGINT NULL,
    subject_user_id BIGINT NULL,
    amount_coins NUMERIC(18, 2) NULL,
    amount_rub NUMERIC(18, 2) NULL,
    balance_before NUMERIC(18, 2) NULL,
    balance_after NUMERIC(18, 2) NULL,
    entity_type VARCHAR(32) NULL,
    entity_id VARCHAR(128) NULL,
    idempotency_key VARCHAR(128) NULL,
    source VARCHAR(32) NOT NULL DEFAULT 'api',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_core_activity_events_created_at
    ON core_activity_events (created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_core_activity_events_category
    ON core_activity_events (event_category, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_core_activity_events_subject
    ON core_activity_events (subject_user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_core_activity_events_status
    ON core_activity_events (status, created_at DESC);
