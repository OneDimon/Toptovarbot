ALTER TABLE product
    ADD COLUMN IF NOT EXISTS quantity INTEGER CHECK (quantity IS NULL OR quantity >= 0);
