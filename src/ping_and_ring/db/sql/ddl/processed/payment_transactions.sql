-- BareONN payment gateway transactions, failed payments, and double-charge tracking (`processed.payment_transactions`)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.payment_transactions (
    transaction_id TEXT PRIMARY KEY,
    order_id TEXT REFERENCES processed.orders (order_id),
    user_id TEXT NOT NULL REFERENCES processed.users (user_id),
    gateway TEXT NOT NULL DEFAULT 'Razorpay',
    payment_method TEXT NOT NULL,
    amount_inr NUMERIC(10, 2) NOT NULL,
    status TEXT NOT NULL,
    utr_or_gateway_ref TEXT,
    is_double_charge BOOLEAN NOT NULL DEFAULT FALSE,
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    settled_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes for payment lookup by order, customer, status/age, and gateway reference
CREATE INDEX IF NOT EXISTS idx_payment_txns_order_id ON processed.payment_transactions (order_id);
CREATE INDEX IF NOT EXISTS idx_payment_txns_user_id ON processed.payment_transactions (user_id);
CREATE INDEX IF NOT EXISTS idx_payment_txns_status_attempted ON processed.payment_transactions (status, attempted_at);
CREATE INDEX IF NOT EXISTS idx_payment_txns_ref ON processed.payment_transactions (utr_or_gateway_ref);

-- Table & column descriptions
COMMENT ON TABLE processed.payment_transactions IS 'Payment transaction ledger tracking Razorpay/COD attempts, failed payments (>5 business days P2 trigger), and double-charge flags.';
COMMENT ON COLUMN processed.payment_transactions.transaction_id IS 'Unique payment transaction identifier in TXN-XXXXX format.';
COMMENT ON COLUMN processed.payment_transactions.order_id IS 'Optional foreign key referencing processed.orders(order_id), NULL for failed checkout attempts without an order.';
COMMENT ON COLUMN processed.payment_transactions.user_id IS 'Foreign key referencing processed.users(user_id).';
COMMENT ON COLUMN processed.payment_transactions.gateway IS 'Payment gateway or tender source: Razorpay or COD.';
COMMENT ON COLUMN processed.payment_transactions.payment_method IS 'Payment method: UPI, Card, NetBanking, Wallet, Store_Credit, or COD.';
COMMENT ON COLUMN processed.payment_transactions.amount_inr IS 'Transaction amount in INR.';
COMMENT ON COLUMN processed.payment_transactions.status IS 'Transaction state: Captured, Pending, Failed, Auto_Reversed, Double_Charged, or Voided.';
COMMENT ON COLUMN processed.payment_transactions.utr_or_gateway_ref IS 'Razorpay payment ID or bank UTR/RRN reference.';
COMMENT ON COLUMN processed.payment_transactions.is_double_charge IS 'TRUE if customer was charged multiple times for the same order (triggers P2 Finance escalation).';
COMMENT ON COLUMN processed.payment_transactions.attempted_at IS 'Timestamp when payment was attempted; > 5 business days in Failed/Pending triggers P2 Finance escalation.';
COMMENT ON COLUMN processed.payment_transactions.settled_at IS 'Timestamp when payment was settled or auto-reversed.';
COMMENT ON COLUMN processed.payment_transactions.created_at IS 'Timestamp when the transaction record was created.';
