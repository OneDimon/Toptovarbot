CREATE TABLE IF NOT EXISTS core_seller_contact_idempotency (
    user_id BIGINT NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    idempotency_key VARCHAR(255) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    response_body JSONB NOT NULL,
    PRIMARY KEY (user_id, idempotency_key)
);
