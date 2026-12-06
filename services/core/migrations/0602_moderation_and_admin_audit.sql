ALTER TABLE confirm_location_seller
    ALTER COLUMN photo TYPE TEXT;

CREATE TABLE IF NOT EXISTS core_admin_audit (
    id BIGSERIAL PRIMARY KEY,
    actor_user_id BIGINT NOT NULL REFERENCES users(user_id),
    action VARCHAR(64) NOT NULL,
    target_user_id BIGINT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_core_admin_audit_actor
    ON core_admin_audit (actor_user_id, created_at DESC);
