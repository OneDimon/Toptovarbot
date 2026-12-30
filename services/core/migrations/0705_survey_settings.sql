CREATE TABLE IF NOT EXISTS core_survey_settings (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    start_time VARCHAR(5) NOT NULL DEFAULT '06:00' CHECK (start_time ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
    end_time VARCHAR(5) NOT NULL DEFAULT '18:00' CHECK (end_time ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
    cache_ttl_hours INTEGER NOT NULL DEFAULT 72 CHECK (cache_ttl_hours BETWEEN 24 AND 120),
    batch_size INTEGER NOT NULL DEFAULT 50 CHECK (batch_size BETWEEN 1 AND 1000),
    CONSTRAINT core_survey_settings_window CHECK (start_time < end_time)
);

INSERT INTO core_survey_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;
