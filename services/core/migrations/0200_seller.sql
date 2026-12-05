CREATE TABLE IF NOT EXISTS location (
    id BIGSERIAL PRIMARY KEY NOT NULL,
    user_id BIGINT NOT NULL REFERENCES users (user_id),
    name_of_place VARCHAR(50),
    sector VARCHAR(50),
    building VARCHAR(50),
    floar VARCHAR(50),
    line VARCHAR(50),
    place VARCHAR(50),
    address VARCHAR(50),
    photo VARCHAR(100)
);

ALTER TABLE location ADD COLUMN IF NOT EXISTS photo_media_id UUID REFERENCES core_media(id);
ALTER TABLE location ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
CREATE INDEX IF NOT EXISTS idx_location_user_id ON location (user_id);

CREATE TABLE IF NOT EXISTS contacts (
    id BIGSERIAL PRIMARY KEY NOT NULL,
    user_id BIGINT NOT NULL REFERENCES users (user_id),
    contacts VARCHAR(50),
    contacts_type VARCHAR(50)
);

ALTER TABLE contacts ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW();
CREATE INDEX IF NOT EXISTS idx_contacts_user_id ON contacts (user_id);
CREATE INDEX IF NOT EXISTS idx_contacts_user_type ON contacts (user_id, contacts_type);
