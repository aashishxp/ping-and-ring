-- BareONN courier shipment tracking, delivery attempts, and MDNR/RTO status (`processed.shipments`)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.shipments (
    shipment_id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES processed.orders (order_id),
    user_id TEXT NOT NULL REFERENCES processed.users (user_id),
    awb_number TEXT,
    courier_partner TEXT NOT NULL,
    delivery_zone TEXT NOT NULL,
    shipment_status TEXT NOT NULL,
    delivery_attempts INTEGER NOT NULL DEFAULT 0,
    is_mdnr BOOLEAN NOT NULL DEFAULT FALSE,
    latest_checkpoint TEXT,
    last_scan_at TIMESTAMPTZ,
    dispatched_at TIMESTAMPTZ,
    delivered_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes for shipment lookup by order, customer, AWB, and status
CREATE INDEX IF NOT EXISTS idx_shipments_order_id ON processed.shipments (order_id);
CREATE INDEX IF NOT EXISTS idx_shipments_user_id ON processed.shipments (user_id);
CREATE INDEX IF NOT EXISTS idx_shipments_awb ON processed.shipments (awb_number);
CREATE INDEX IF NOT EXISTS idx_shipments_status ON processed.shipments (shipment_status);

-- Table & column descriptions
COMMENT ON TABLE processed.shipments IS 'Courier shipment tracking including AWB, delivery attempts (max 3 before RTO), MDNR flags, and checkpoint history.';
COMMENT ON COLUMN processed.shipments.shipment_id IS 'Unique shipment identifier in SHP-XXXXX format.';
COMMENT ON COLUMN processed.shipments.order_id IS 'Foreign key referencing processed.orders(order_id).';
COMMENT ON COLUMN processed.shipments.user_id IS 'Foreign key referencing processed.users(user_id).';
COMMENT ON COLUMN processed.shipments.awb_number IS 'Courier Air Waybill tracking number.';
COMMENT ON COLUMN processed.shipments.courier_partner IS 'Assigned courier partner: Delhivery, Blue Dart, or XpressBees.';
COMMENT ON COLUMN processed.shipments.delivery_zone IS 'BareONN shipping zone (Zone A through Zone E).';
COMMENT ON COLUMN processed.shipments.shipment_status IS 'Shipment state: Packed, Dispatched, In Transit, Out for Delivery, Delivered, RTO Initiated, RTO Delivered, or Lost in Transit.';
COMMENT ON COLUMN processed.shipments.delivery_attempts IS 'Number of delivery attempts made by courier (3 failed attempts trigger RTO).';
COMMENT ON COLUMN processed.shipments.is_mdnr IS 'TRUE if shipment is Marked Delivered Not Received (triggers P2 Logistics escalation).';
COMMENT ON COLUMN processed.shipments.latest_checkpoint IS 'Latest courier scan location and status description.';
COMMENT ON COLUMN processed.shipments.last_scan_at IS 'Timestamp of the latest courier checkpoint scan.';
COMMENT ON COLUMN processed.shipments.dispatched_at IS 'Timestamp when the parcel was handed over to the courier.';
COMMENT ON COLUMN processed.shipments.delivered_at IS 'Timestamp when the parcel was marked delivered.';
COMMENT ON COLUMN processed.shipments.created_at IS 'Timestamp when the shipment record was created.';
COMMENT ON COLUMN processed.shipments.updated_at IS 'Timestamp when the shipment record was last updated.';
