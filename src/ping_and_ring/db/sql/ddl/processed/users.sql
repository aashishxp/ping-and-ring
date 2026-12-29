-- BareONN customer profile, wallet balance, and COD eligibility state (`processed.users`)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.users (
    user_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    phone TEXT UNIQUE NOT NULL,
    default_address JSONB NOT NULL DEFAULT '{}'::jsonb,
    store_credit_balance_inr NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    store_credit_expires_at TIMESTAMPTZ,
    cod_refusal_count_90d INT NOT NULL DEFAULT 0,
    cod_disabled_until TIMESTAMPTZ,
    is_first_order_completed BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Lookup indexes for Tier 1 / Tier 2 customer verification
CREATE INDEX IF NOT EXISTS idx_users_phone ON processed.users (phone);
CREATE INDEX IF NOT EXISTS idx_users_email ON processed.users (email);

-- Table & column descriptions
COMMENT ON TABLE processed.users IS 'Registered BareONN customers, default delivery address, Store Credit wallet balance, and COD eligibility tracking.';
COMMENT ON COLUMN processed.users.user_id IS 'Unique customer identifier (e.g., USR-1001).';
COMMENT ON COLUMN processed.users.full_name IS 'Customer full name used for Tier 1 caller-ID confirmation on telephony and greetings.';
COMMENT ON COLUMN processed.users.email IS 'Registered email address used for Tier 2 verification, GST invoices, and payout/upload links.';
COMMENT ON COLUMN processed.users.phone IS 'Registered 10-digit Indian mobile number used for Tier 1/Tier 2 verification and SMS OTPs.';
COMMENT ON COLUMN processed.users.default_address IS 'Default shipping address JSONB: {line1, city, state, pincode, zone}.';
COMMENT ON COLUMN processed.users.store_credit_balance_inr IS 'Available BareONN Store Credit balance in INR (requires Tier 2 verification to disclose).';
COMMENT ON COLUMN processed.users.store_credit_expires_at IS 'Expiration timestamp for Store Credit (valid 90 calendar days from issue or restoration).';
COMMENT ON COLUMN processed.users.cod_refusal_count_90d IS 'Number of refused COD deliveries in the rolling 90-day window (2+ disables COD for 90 days).';
COMMENT ON COLUMN processed.users.cod_disabled_until IS 'Timestamp until which Cash on Delivery is disabled for this account due to repeated refusals.';
COMMENT ON COLUMN processed.users.is_first_order_completed IS 'TRUE once the customer has completed their first order; governs BARE10 promo and 14-day First-Order Satisfaction Guarantee.';
COMMENT ON COLUMN processed.users.created_at IS 'Timestamp when the customer record was created.';
COMMENT ON COLUMN processed.users.updated_at IS 'Timestamp when the customer record was last updated.';
