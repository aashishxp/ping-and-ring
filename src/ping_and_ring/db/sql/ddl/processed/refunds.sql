-- BareONN refund transactions, split-payment breakdowns, and UTR/ARN tracking (`processed.refunds`)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.refunds (
    refund_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES processed.orders (order_id),
    claim_id TEXT REFERENCES processed.returns_and_claims (claim_id),
    user_id TEXT NOT NULL REFERENCES processed.users (user_id),
    destination TEXT NOT NULL,                  -- UPI, Card, NetBanking, COD_Payout_Link, Store_Credit
    prepaid_refund_inr NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    store_credit_restored_inr NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    total_refund_inr NUMERIC(10, 2) NOT NULL,
    utr_or_arn TEXT,
    status TEXT NOT NULL DEFAULT 'Initiated',   -- Initiated, Processed, Delayed, Failed
    initiated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ
);

-- Indexes for refund status lookup, delayed-refund SLA checks, and UTR tracking
CREATE INDEX IF NOT EXISTS idx_refunds_order_id ON processed.refunds (order_id);
CREATE INDEX IF NOT EXISTS idx_refunds_user_id ON processed.refunds (user_id);
CREATE INDEX IF NOT EXISTS idx_refunds_status_initiated ON processed.refunds (status, initiated_at);

-- Table & column descriptions
COMMENT ON TABLE processed.refunds IS 'Refund ledger tracking prepaid reversals, COD payout links, restored Store Credit, UTR/ARN references, and delayed-refund P2 escalation thresholds.';
COMMENT ON COLUMN processed.refunds.refund_id IS 'Unique refund identifier in RFD-XXXXX format.';
COMMENT ON COLUMN processed.refunds.order_id IS 'Foreign key referencing processed.orders(order_id).';
COMMENT ON COLUMN processed.refunds.claim_id IS 'Optional foreign key referencing processed.returns_and_claims(claim_id) when triggered by a return/claim.';
COMMENT ON COLUMN processed.refunds.user_id IS 'Foreign key referencing processed.users(user_id).';
COMMENT ON COLUMN processed.refunds.destination IS 'Refund destination: UPI, Card, NetBanking, COD_Payout_Link, or Store_Credit.';
COMMENT ON COLUMN processed.refunds.prepaid_refund_inr IS 'Portion of refund credited back to original prepaid mode or COD payout link (INR).';
COMMENT ON COLUMN processed.refunds.store_credit_restored_inr IS 'Portion of refund restored/issued as BareONN Store Credit with 90-day validity (INR).';
COMMENT ON COLUMN processed.refunds.total_refund_inr IS 'Total refund amount in INR (prepaid_refund_inr + store_credit_restored_inr).';
COMMENT ON COLUMN processed.refunds.utr_or_arn IS 'Bank/gateway Unique Transaction Reference (UTR) or Acquirer Reference Number (ARN) once initiated.';
COMMENT ON COLUMN processed.refunds.status IS 'Refund state: Initiated, Processed, Delayed, or Failed.';
COMMENT ON COLUMN processed.refunds.initiated_at IS 'Timestamp when refund was initiated; > 7 business days in Initiated/Delayed triggers P2 Finance escalation.';
COMMENT ON COLUMN processed.refunds.completed_at IS 'Timestamp when refund was settled to customer account or wallet.';
