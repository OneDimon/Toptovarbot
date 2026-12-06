ALTER TABLE verification_tasks
    DROP CONSTRAINT IF EXISTS verification_tasks_seller_id_status_key;

CREATE UNIQUE INDEX IF NOT EXISTS uq_vtasks_seller_active
    ON verification_tasks (seller_id)
    WHERE status IN ('pending', 'taken');

ALTER TABLE verification_tasks
    ALTER COLUMN location_photo TYPE TEXT;
