-- BareONN customer orders, payment breakdown, and shipping status (`processed.orders`)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.orders (
    order_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES processed.users (user_id),
    status TEXT NOT NULL,
    payment_method TEXT NOT NULL,
    payment_status TEXT NOT NULL,
    promo_code TEXT,
    subtotal_inr NUMERIC(10, 2) NOT NULL,
    promo_discount_inr NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    shipping_fee_inr NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    cod_fee_inr NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    store_credit_used_inr NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    amount_payable_inr NUMERIC(10, 2) NOT NULL,
    courier_partner TEXT,
    awb_number TEXT,
    delivery_zone TEXT NOT NULL,
    shipping_address JSONB NOT NULL,
    is_first_order BOOLEAN NOT NULL DEFAULT FALSE,
    expected_delivery_date DATE,
    dispatched_at TIMESTAMPTZ,
    delivered_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes for order lookup by customer, lifecycle stage, and courier AWB
CREATE INDEX IF NOT EXISTS idx_orders_user_id ON processed.orders (user_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON processed.orders (status);
CREATE INDEX IF NOT EXISTS idx_orders_awb ON processed.orders (awb_number);

-- Table & column descriptions
COMMENT ON TABLE processed.orders IS 'Customer orders including lifecycle status, payment breakdown, courier tracking, and delivery timestamps.';
COMMENT ON COLUMN processed.orders.order_id IS 'Customer-facing Order ID in BO-XXXXXX format.';
COMMENT ON COLUMN processed.orders.user_id IS 'Foreign key referencing processed.users(user_id).';
COMMENT ON COLUMN processed.orders.status IS 'Live warehouse/courier stage: Order Placed, Packed, Dispatched, In Transit, Out for Delivery, Delivered, Cancelled, RTO Initiated, or RTO Delivered.';
COMMENT ON COLUMN processed.orders.payment_method IS 'Payment mode chosen at checkout: prepaid or cod.';
COMMENT ON COLUMN processed.orders.payment_status IS 'Payment state: paid, pending, failed, refunded, partially_refunded, or voided.';
COMMENT ON COLUMN processed.orders.promo_code IS 'Applied promo code if any (e.g., BARE10, PREPAID5).';
COMMENT ON COLUMN processed.orders.subtotal_inr IS 'Gross cart subtotal in INR before promo discounts, fees, and Store Credit.';
COMMENT ON COLUMN processed.orders.promo_discount_inr IS 'Discount amount in INR from the applied promo code.';
COMMENT ON COLUMN processed.orders.shipping_fee_inr IS 'Prepaid shipping fee in INR (49 INR if net prepaid subtotal < 499 INR, else 0).';
COMMENT ON COLUMN processed.orders.cod_fee_inr IS 'Flat all-inclusive COD fee in INR (59 INR for COD orders between 249 and 2000 INR).';
COMMENT ON COLUMN processed.orders.store_credit_used_inr IS 'BareONN Store Credit redeemed on this order in INR (prepaid orders only).';
COMMENT ON COLUMN processed.orders.amount_payable_inr IS 'Net payable amount in INR after promo discount, fees, and Store Credit.';
COMMENT ON COLUMN processed.orders.courier_partner IS 'Assigned courier partner: Delhivery, Blue Dart, or XpressBees (NULL before dispatch).';
COMMENT ON COLUMN processed.orders.awb_number IS 'Courier Air Waybill tracking number (NULL while in Order Placed status).';
COMMENT ON COLUMN processed.orders.delivery_zone IS 'BareONN shipping zone (Zone A through Zone E) determining transit SLA.';
COMMENT ON COLUMN processed.orders.shipping_address IS 'Order-specific shipping address JSONB snapshot (masked until Tier 2 verification).';
COMMENT ON COLUMN processed.orders.is_first_order IS 'TRUE if this was the customer first BareONN order (determines 14-day Satisfaction Guarantee eligibility).';
COMMENT ON COLUMN processed.orders.expected_delivery_date IS 'Estimated delivery date based on dispatch time and delivery_zone.';
COMMENT ON COLUMN processed.orders.dispatched_at IS 'Timestamp when the parcel was handed over to the courier partner.';
COMMENT ON COLUMN processed.orders.delivered_at IS 'Timestamp when the parcel was marked delivered (starts 48h damage, 7d return, and 14d guarantee windows).';
COMMENT ON COLUMN processed.orders.created_at IS 'Timestamp when the order was placed.';
COMMENT ON COLUMN processed.orders.updated_at IS 'Timestamp when the order was last updated.';
