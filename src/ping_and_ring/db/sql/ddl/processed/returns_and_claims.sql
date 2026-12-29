-- BareONN returns, transit damage, defect, and safety claims (`processed.returns_and_claims`)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.returns_and_claims (
    claim_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES processed.orders (order_id),
    user_id TEXT NOT NULL REFERENCES processed.users (user_id),
    sku TEXT NOT NULL,
    claim_type TEXT NOT NULL,                   -- voluntary_return, first_order_guarantee, transit_damage, missing_item, wrong_item, expiry_defect, adverse_reaction
    status TEXT NOT NULL DEFAULT 'Requested',   -- Requested, Pickup Scheduled, QC Pending, Approved, Rejected, Completed
    resolution_mode TEXT NOT NULL,              -- store_credit, original_payment, cod_payout_link, free_replacement
    reverse_pickup_fee_inr NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    pickup_attempts INT NOT NULL DEFAULT 0 CHECK (pickup_attempts >= 0 AND pickup_attempts <= 2),
    media_urls TEXT[] NOT NULL DEFAULT '{}',
    media_upload_expires_at TIMESTAMPTZ,
    batch_code TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes for lookup by order, customer, claim type, and status
CREATE INDEX IF NOT EXISTS idx_returns_claims_order_id ON processed.returns_and_claims (order_id);
CREATE INDEX IF NOT EXISTS idx_returns_claims_user_id ON processed.returns_and_claims (user_id);
CREATE INDEX IF NOT EXISTS idx_returns_claims_status ON processed.returns_and_claims (status);

-- Table & column descriptions
COMMENT ON TABLE processed.returns_and_claims IS 'Customer return requests, First-Order Satisfaction Guarantee claims, transit damage/missing/wrong-item claims, and adverse reaction reports.';
COMMENT ON COLUMN processed.returns_and_claims.claim_id IS 'Unique claim/return identifier in CLM-XXXXX format.';
COMMENT ON COLUMN processed.returns_and_claims.order_id IS 'Foreign key referencing processed.orders(order_id).';
COMMENT ON COLUMN processed.returns_and_claims.user_id IS 'Foreign key referencing processed.users(user_id).';
COMMENT ON COLUMN processed.returns_and_claims.sku IS 'Product or bundle SKU covered by this return or claim.';
COMMENT ON COLUMN processed.returns_and_claims.claim_type IS 'Claim category: voluntary_return, first_order_guarantee, transit_damage, missing_item, wrong_item, expiry_defect, or adverse_reaction.';
COMMENT ON COLUMN processed.returns_and_claims.status IS 'Claim workflow status: Requested, Pickup Scheduled, QC Pending, Approved, Rejected, or Completed.';
COMMENT ON COLUMN processed.returns_and_claims.resolution_mode IS 'Selected resolution: store_credit, original_payment, cod_payout_link, or free_replacement.';
COMMENT ON COLUMN processed.returns_and_claims.reverse_pickup_fee_inr IS 'Reverse pickup fee in INR (0.00 for Store Credit or mandatory exceptions; 49.00 for voluntary return to original mode/COD payout).';
COMMENT ON COLUMN processed.returns_and_claims.pickup_attempts IS 'Number of reverse pickup attempts completed (maximum 2 per Doc 02).';
COMMENT ON COLUMN processed.returns_and_claims.media_urls IS 'Uploaded photo/video evidence URLs (90-day retention for logistics; 1-year retention for P1 safety claims).';
COMMENT ON COLUMN processed.returns_and_claims.media_upload_expires_at IS 'Expiration timestamp for the 24-hour SMS/Email photo-upload link.';
COMMENT ON COLUMN processed.returns_and_claims.batch_code IS 'Manufacturing batch code from bottle/tube, mandatory for expiry_defect and adverse_reaction claims.';
COMMENT ON COLUMN processed.returns_and_claims.notes IS 'Structured claim notes, symptoms, or warehouse QC remarks.';
COMMENT ON COLUMN processed.returns_and_claims.created_at IS 'Timestamp when the return or claim was created.';
COMMENT ON COLUMN processed.returns_and_claims.updated_at IS 'Timestamp when the return or claim was last updated.';
