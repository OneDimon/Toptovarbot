-- Additive indexes for catalog search (TOV-020)
DO $$
BEGIN
    IF to_regclass('public.categories_product') IS NOT NULL THEN
        CREATE INDEX IF NOT EXISTS idx_categories_product_cat1_lower
            ON categories_product (LOWER(category_one));
        CREATE INDEX IF NOT EXISTS idx_categories_product_cat2_lower
            ON categories_product (LOWER(category_two));
        CREATE INDEX IF NOT EXISTS idx_categories_product_cat3_lower
            ON categories_product (LOWER(category_three));
    END IF;

    IF to_regclass('public.product') IS NOT NULL THEN
        CREATE INDEX IF NOT EXISTS idx_product_cat1_lower
            ON product (LOWER(category));
        CREATE INDEX IF NOT EXISTS idx_product_cat2_lower
            ON product (LOWER(category_two));
        CREATE INDEX IF NOT EXISTS idx_product_cat3_lower
            ON product (LOWER(category_three));
    END IF;

    IF to_regclass('public.categories_search') IS NOT NULL THEN
        CREATE INDEX IF NOT EXISTS idx_categories_search_link
            ON categories_search (link);
    END IF;
END $$;
