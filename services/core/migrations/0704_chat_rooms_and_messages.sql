CREATE TABLE IF NOT EXISTS chat_rooms (
    id BIGSERIAL PRIMARY KEY,
    room_type VARCHAR(16) NOT NULL CHECK (room_type IN ('community', 'direct')),
    buyer_id BIGINT REFERENCES users(user_id) ON DELETE CASCADE,
    seller_id BIGINT REFERENCES users(user_id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL DEFAULT '',
    subtitle VARCHAR(300) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_message_at TIMESTAMPTZ NULL,
    CONSTRAINT chk_chat_rooms_direct_users CHECK (
        (room_type = 'community' AND buyer_id IS NULL AND seller_id IS NULL)
        OR (room_type = 'direct' AND buyer_id IS NOT NULL AND seller_id IS NOT NULL AND buyer_id <> seller_id)
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_rooms_community
    ON chat_rooms (room_type)
    WHERE room_type = 'community';

CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_rooms_direct_pair
    ON chat_rooms (buyer_id, seller_id)
    WHERE room_type = 'direct';

CREATE INDEX IF NOT EXISTS idx_chat_rooms_buyer_updated
    ON chat_rooms (buyer_id, last_message_at DESC NULLS LAST, id DESC)
    WHERE room_type = 'direct';

CREATE INDEX IF NOT EXISTS idx_chat_rooms_seller_updated
    ON chat_rooms (seller_id, last_message_at DESC NULLS LAST, id DESC)
    WHERE room_type = 'direct';

CREATE TABLE IF NOT EXISTS chat_messages (
    id BIGSERIAL PRIMARY KEY,
    room_id BIGINT NOT NULL REFERENCES chat_rooms(id) ON DELETE CASCADE,
    sender_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    body TEXT NOT NULL CHECK (char_length(btrim(body)) BETWEEN 1 AND 2000),
    idempotency_key VARCHAR(128) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_room_id
    ON chat_messages (room_id, id DESC);

CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_messages_idempotency
    ON chat_messages (room_id, sender_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

INSERT INTO chat_rooms (room_type, title, subtitle)
VALUES ('community', 'Чат сообщества', 'Обсуждения и вопросы участников')
ON CONFLICT (room_type) WHERE room_type = 'community' DO NOTHING;
