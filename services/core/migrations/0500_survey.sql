CREATE TABLE IF NOT EXISTS core_surveys (
    id BIGSERIAL PRIMARY KEY,
    buyer_id BIGINT NOT NULL,
    category_id BIGINT,
    category_name VARCHAR(255),
    product_name VARCHAR(500) NOT NULL,
    photo_url TEXT,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    result_hash VARCHAR(64) NOT NULL UNIQUE,
    intermediate_notified_at TIMESTAMPTZ,
    final_notified_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_core_surveys_buyer_status ON core_surveys (buyer_id, status);
CREATE INDEX IF NOT EXISTS idx_core_surveys_result_hash ON core_surveys (result_hash);

CREATE TABLE IF NOT EXISTS core_survey_assignments (
    id BIGSERIAL PRIMARY KEY,
    survey_id BIGINT NOT NULL REFERENCES core_surveys(id) ON DELETE CASCADE,
    seller_id BIGINT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (survey_id, seller_id)
);

CREATE INDEX IF NOT EXISTS idx_core_survey_assignments_seller_status ON core_survey_assignments (seller_id, status);

CREATE TABLE IF NOT EXISTS core_survey_responses (
    id BIGSERIAL PRIMARY KEY,
    survey_id BIGINT NOT NULL REFERENCES core_surveys(id) ON DELETE CASCADE,
    assignment_id BIGINT NOT NULL REFERENCES core_survey_assignments(id) ON DELETE CASCADE,
    seller_id BIGINT NOT NULL,
    response_type VARCHAR(32) NOT NULL,
    price NUMERIC(12, 2),
    quantity INTEGER,
    photo_url TEXT,
    analogs JSONB,
    wait_days INTEGER,
    comment TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (assignment_id)
);

CREATE INDEX IF NOT EXISTS idx_core_survey_responses_survey ON core_survey_responses (survey_id);
