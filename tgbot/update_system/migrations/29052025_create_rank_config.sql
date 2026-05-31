-- Migration: rank_config — конфигурация статусов реферальной программы (Coral Club модель)
-- 1 коин = 1 юань ≈ 12.5 руб на момент разработки

CREATE TABLE IF NOT EXISTS rank_config (
    rank_name           VARCHAR(50) PRIMARY KEY,
    min_nso             BIGINT NOT NULL DEFAULT 0,   -- минимальный накопительный СО
    min_lo_month        BIGINT NOT NULL DEFAULT 0,   -- минимальный ЛО в месяц (коины)
    min_lgo_month       BIGINT NOT NULL DEFAULT 0,   -- минимальный ЛГО в месяц (только Директор)
    discount_lo_pct     NUMERIC(5,2) NOT NULL DEFAULT 0,  -- скидка с ЛО %
    discount_go_min_pct NUMERIC(5,2) NOT NULL DEFAULT 0,  -- минимальная скидка с ГО %
    discount_go_max_pct NUMERIC(5,2) NOT NULL DEFAULT 0,  -- максимальная скидка с ГО %
    subscription_cost   BIGINT NOT NULL DEFAULT 0,   -- стоимость подписки в коинах
    sort_order          INT NOT NULL DEFAULT 0        -- порядок для сравнения статусов
);

-- Наполнение статусами
INSERT INTO rank_config VALUES
  ('ASSISTANT', 0,    0,    0,    0,   0,  0,  0,   0),
  ('STAR_1',    0,    229,  0,    5,   5,  5,  20,  1),
  ('STAR_2',    1600, 457,  0,    10,  5,  10, 40,  2),
  ('STAR_3',    3200, 800,  0,    15,  5,  15, 70,  3),
  ('DIRECTOR',  4800, 800,  5714, 20,  5,  20, 70,  4)
ON CONFLICT (rank_name) DO UPDATE SET
  min_nso             = EXCLUDED.min_nso,
  min_lo_month        = EXCLUDED.min_lo_month,
  min_lgo_month       = EXCLUDED.min_lgo_month,
  discount_lo_pct     = EXCLUDED.discount_lo_pct,
  discount_go_min_pct = EXCLUDED.discount_go_min_pct,
  discount_go_max_pct = EXCLUDED.discount_go_max_pct,
  subscription_cost   = EXCLUDED.subscription_cost,
  sort_order          = EXCLUDED.sort_order;
