ALTER TABLE referral ADD COLUMN IF NOT EXISTS nso INTEGER NOT NULL DEFAULT 0;
ALTER TABLE referral ADD COLUMN IF NOT EXISTS lgo INTEGER NOT NULL DEFAULT 0;
ALTER TABLE referral ADD COLUMN IF NOT EXISTS sgo INTEGER NOT NULL DEFAULT 0;
ALTER TABLE referral ADD COLUMN IF NOT EXISTS locked_min_rank VARCHAR(32) NOT NULL DEFAULT 'ASSISTANT';
ALTER TABLE referral ADD COLUMN IF NOT EXISTS rank_history JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE referral ADD COLUMN IF NOT EXISTS was_director_prev_month BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE referral ADD COLUMN IF NOT EXISTS ever_director BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE referral
SET nso = GREATEST(COALESCE(nso, 0), COALESCE(sop, 0))
WHERE nso = 0 AND COALESCE(sop, 0) > 0;

ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS min_director_branches INTEGER NOT NULL DEFAULT 0;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS min_master_branches INTEGER NOT NULL DEFAULT 0;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS min_directors_in_gens INTEGER NOT NULL DEFAULT 0;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS directors_gen_depth INTEGER NOT NULL DEFAULT 0;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS alt_directors_in_gens INTEGER NOT NULL DEFAULT 0;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS alt_min_sop INTEGER NOT NULL DEFAULT 0;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS requires_50_50_rule BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS super_bonus_pct NUMERIC(5, 2) NOT NULL DEFAULT 0;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS gen_rates_lgo JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS gen_rates_sgo JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS infinity_bonus_pct NUMERIC(5, 2) NOT NULL DEFAULT 0;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS is_director_rank BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE rank_config ADD COLUMN IF NOT EXISTS is_master_rank BOOLEAN NOT NULL DEFAULT FALSE;

INSERT INTO rank_config (
    rank_name,
    sort_order,
    min_nso,
    min_lo_month,
    min_lgo_month,
    subscription_cost,
    discount_lo_pct,
    discount_go_min_pct,
    discount_go_max_pct,
    min_director_branches,
    min_master_branches,
    min_directors_in_gens,
    directors_gen_depth,
    alt_directors_in_gens,
    alt_min_sop,
    requires_50_50_rule,
    super_bonus_pct,
    gen_rates_lgo,
    gen_rates_sgo,
    infinity_bonus_pct,
    is_director_rank,
    is_master_rank
)
VALUES
    ('ASSISTANT',        0,  0,    0,   0,   20,  0,  0, 0,  0,  0,  0,  0,  0,  0,     FALSE, 0,  '[]'::jsonb,             '[]'::jsonb,             0, FALSE, FALSE),
    ('STAR_1',           1,  0,    20,  0,   20,  5,  0, 0,  0,  0,  0,  0,  0,  0,     FALSE, 0,  '[]'::jsonb,             '[]'::jsonb,             0, FALSE, FALSE),
    ('STAR_2',           2,  1000, 20,  0,   25,  10, 5, 5,  0,  0,  0,  0,  0,  0,     FALSE, 0,  '[]'::jsonb,             '[]'::jsonb,             0, FALSE, FALSE),
    ('STAR_3',           3,  2000, 40,  0,   40,  15, 5, 10, 0,  0,  0,  0,  0,  0,     FALSE, 0,  '[]'::jsonb,             '[]'::jsonb,             0, FALSE, FALSE),
    ('DIRECTOR',         4,  3000, 70,  500, 70,  20, 5, 15, 0,  0,  0,  0,  0,  0,     FALSE, 25, '[]'::jsonb,             '[]'::jsonb,             0, TRUE,  FALSE),
    ('SILVER_DIRECTOR',  5,  3000, 70,  500, 70,  20, 5, 15, 1,  0,  1,  1,  0,  0,     FALSE, 25, '[9,7]'::jsonb,          '[9,5]'::jsonb,          0, TRUE,  FALSE),
    ('GOLD_DIRECTOR',    6,  3000, 70,  500, 80,  20, 5, 15, 2,  0,  3,  2,  2,  2400,  FALSE, 20, '[9,7,5]'::jsonb,        '[9,5,3]'::jsonb,        0, TRUE,  FALSE),
    ('EMERALD_DIRECTOR', 7,  3000, 70,  500, 90,  20, 5, 15, 3,  0,  6,  3,  4,  4800,  FALSE, 20, '[9,7,5,5]'::jsonb,      '[9,5,3,3]'::jsonb,      0, TRUE,  FALSE),
    ('DIAMOND_DIRECTOR', 8,  3000, 100, 500, 100, 20, 5, 15, 4,  0,  12, 5,  8,  9600,  TRUE,  20, '[9,7,5,5,5]'::jsonb,    '[9,5,3,3,3]'::jsonb,    1, TRUE,  FALSE),
    ('DIAMOND_PLUS',     9,  3000, 100, 500, 110, 20, 5, 15, 4,  0,  18, 5,  12, 14400, TRUE,  20, '[10,7,5,5,5]'::jsonb,   '[10,5,3,3,3]'::jsonb,   2, TRUE,  FALSE),
    ('BRONZE_MASTER',    10, 3000, 100, 500, 120, 20, 5, 15, 5,  0,  24, 6,  16, 19200, TRUE,  20, '[11,7,5,5,5,4]'::jsonb, '[11,5,3,3,3,2]'::jsonb, 3, TRUE,  TRUE),
    ('SILVER_MASTER',    11, 3000, 100, 500, 140, 20, 5, 15, 5,  1,  36, 6,  24, 28800, TRUE,  20, '[12,7,5,5,5,4]'::jsonb, '[12,5,3,3,3,2]'::jsonb, 4, TRUE,  TRUE),
    ('GOLD_MASTER',      12, 3000, 100, 500, 160, 20, 5, 15, 7,  3,  0,  0,  0,  0,     FALSE, 20, '[13,7,5,5,5,4]'::jsonb, '[13,5,3,3,3,2]'::jsonb, 5, TRUE,  TRUE),
    ('PLATINUM_MASTER',  13, 3000, 100, 0,   180, 20, 5, 15, 7,  6,  0,  0,  0,  0,     FALSE, 20, '[14,7,5,5,5,4]'::jsonb, '[14,5,3,3,3,2]'::jsonb, 6, TRUE,  TRUE),
    ('STAR_MASTER',      14, 3000, 100, 0,   200, 20, 5, 15, 10, 10, 0,  0,  0,  0,     FALSE, 20, '[15,7,5,5,5,4]'::jsonb, '[15,5,3,3,3,2]'::jsonb, 7, TRUE,  TRUE)
ON CONFLICT (rank_name) DO UPDATE SET
    sort_order = EXCLUDED.sort_order,
    min_nso = EXCLUDED.min_nso,
    min_lo_month = EXCLUDED.min_lo_month,
    min_lgo_month = EXCLUDED.min_lgo_month,
    subscription_cost = EXCLUDED.subscription_cost,
    discount_lo_pct = EXCLUDED.discount_lo_pct,
    discount_go_min_pct = EXCLUDED.discount_go_min_pct,
    discount_go_max_pct = EXCLUDED.discount_go_max_pct,
    min_director_branches = EXCLUDED.min_director_branches,
    min_master_branches = EXCLUDED.min_master_branches,
    min_directors_in_gens = EXCLUDED.min_directors_in_gens,
    directors_gen_depth = EXCLUDED.directors_gen_depth,
    alt_directors_in_gens = EXCLUDED.alt_directors_in_gens,
    alt_min_sop = EXCLUDED.alt_min_sop,
    requires_50_50_rule = EXCLUDED.requires_50_50_rule,
    super_bonus_pct = EXCLUDED.super_bonus_pct,
    gen_rates_lgo = EXCLUDED.gen_rates_lgo,
    gen_rates_sgo = EXCLUDED.gen_rates_sgo,
    infinity_bonus_pct = EXCLUDED.infinity_bonus_pct,
    is_director_rank = EXCLUDED.is_director_rank,
    is_master_rank = EXCLUDED.is_master_rank;

CREATE TABLE IF NOT EXISTS referral_payout_guard (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    max_total_payout_pct NUMERIC(5, 2) NOT NULL DEFAULT 78.00,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO referral_payout_guard (id, max_total_payout_pct)
VALUES (1, 78.00)
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS referral_monthly_snapshots (
    id BIGSERIAL PRIMARY KEY,
    period_key VARCHAR(32) NOT NULL,
    user_id BIGINT NOT NULL,
    prev_rank VARCHAR(32),
    earned_rank VARCHAR(32),
    new_rank VARCHAR(32),
    locked_min_rank VARCHAR(32),
    lo INTEGER,
    nso INTEGER,
    lgo INTEGER,
    sgo INTEGER,
    sop INTEGER,
    bonus_part1 NUMERIC(18,2),
    bonus_super NUMERIC(18,2),
    bonus_generations NUMERIC(18,2),
    bonus_infinity NUMERIC(18,2),
    bonus_total NUMERIC(18,2),
    payout_scale NUMERIC(10,6),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (period_key, user_id)
);

CREATE INDEX IF NOT EXISTS idx_referral_monthly_snapshots_user
    ON referral_monthly_snapshots (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_referral_referrer_id
    ON referral (referrer_id);

CREATE INDEX IF NOT EXISTS idx_referral_user_id
    ON referral (user_id);

CREATE INDEX IF NOT EXISTS idx_coin_transactions_user_id_id
    ON coin_transactions (user_id, id DESC);
