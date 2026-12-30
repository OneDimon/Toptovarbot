CREATE TABLE IF NOT EXISTS core_survey_cache_invalidations (
    seller_id BIGINT NOT NULL,
    category_id BIGINT NOT NULL,
    product_name TEXT NOT NULL,
    invalidated_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (seller_id, category_id, product_name)
);
