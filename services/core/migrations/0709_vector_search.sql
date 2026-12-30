CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS core_vector_search_settings (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    similarity_threshold DOUBLE PRECISION NOT NULL DEFAULT 0.60
        CHECK (similarity_threshold >= 0 AND similarity_threshold <= 1),
    match_limit INTEGER NOT NULL DEFAULT 50
        CHECK (match_limit BETWEEN 1 AND 200)
);

INSERT INTO core_vector_search_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS product_embedding (
    product_id BIGINT PRIMARY KEY REFERENCES product(id) ON DELETE CASCADE,
    model_id TEXT NOT NULL,
    dim INTEGER NOT NULL CHECK (dim = 384),
    content_hash TEXT NOT NULL,
    embedding vector(384) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_product_embedding_hnsw
    ON product_embedding USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS product_embed_jobs (
    product_id BIGINT PRIMARY KEY REFERENCES product(id) ON DELETE CASCADE,
    status VARCHAR(16) NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_product_embed_jobs_pending
    ON product_embed_jobs (status, available_at);

CREATE TABLE IF NOT EXISTS core_survey_search_jobs (
    survey_id BIGINT PRIMARY KEY REFERENCES core_surveys(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
