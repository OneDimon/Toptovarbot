ALTER TABLE core_surveys
    ADD COLUMN IF NOT EXISTS scheduled_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS dispatched_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS queued_seller_ids BIGINT[];

CREATE INDEX IF NOT EXISTS idx_core_surveys_dispatch_queue
    ON core_surveys (scheduled_at, id) WHERE status = 'queued';

ALTER TABLE core_survey_responses
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS from_cache BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS expected_on DATE;

CREATE INDEX IF NOT EXISTS idx_core_surveys_category_product
    ON core_surveys (category_id, lower(btrim(product_name) COLLATE "und-x-icu"));
