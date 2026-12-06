CREATE UNIQUE INDEX IF NOT EXISTS uq_coin_tx_method_payment_id
    ON coin_transactions (payment_method, payment_id)
    WHERE payment_method IS NOT NULL AND payment_id IS NOT NULL;
