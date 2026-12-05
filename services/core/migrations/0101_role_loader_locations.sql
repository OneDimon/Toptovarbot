-- Shared with the Telegram bot's loader profile.
CREATE TABLE IF NOT EXISTS location_loader (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL UNIQUE REFERENCES users (user_id),
    name_of_place VARCHAR(50),
    sector VARCHAR(50),
    building VARCHAR(50),
    floar VARCHAR(50),
    address VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS location_loader_lines (
    id BIGSERIAL PRIMARY KEY,
    location_loader_id BIGINT NOT NULL REFERENCES location_loader (id),
    line VARCHAR(50)
);

CREATE INDEX IF NOT EXISTS idx_location_loader_lines_location_id
    ON location_loader_lines (location_loader_id);
