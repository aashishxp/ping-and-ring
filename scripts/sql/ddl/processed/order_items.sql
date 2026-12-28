-- BareONN order line items (`processed.order_items`)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.order_items (
    id SERIAL PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES processed.orders (order_id) ON DELETE CASCADE,
    sku TEXT NOT NULL,
    item_type TEXT NOT NULL,
    item_name TEXT NOT NULL,
    quantity INT NOT NULL CHECK (quantity > 0),
    unit_price_inr NUMERIC(10, 2) NOT NULL,
    line_total_inr NUMERIC(10, 2) NOT NULL,
    batch_code TEXT
);

-- Indexes for order-level retrieval and SKU/batch-level queries
CREATE INDEX IF NOT EXISTS idx_order_items_order_id ON processed.order_items (order_id);
CREATE INDEX IF NOT EXISTS idx_order_items_sku ON processed.order_items (sku);

-- Table & column descriptions
COMMENT ON TABLE processed.order_items IS 'Line items belonging to each order, supporting multi-SKU orders, partial returns, damage claims, and batch tracking.';
COMMENT ON COLUMN processed.order_items.id IS 'Surrogate primary key for the order line item.';
COMMENT ON COLUMN processed.order_items.order_id IS 'Foreign key referencing processed.orders(order_id); cascades on delete.';
COMMENT ON COLUMN processed.order_items.sku IS 'Product or bundle SKU ordered (matches processed.products.sku or processed.bundles.sku).';
COMMENT ON COLUMN processed.order_items.item_type IS 'Line item type: product or bundle.';
COMMENT ON COLUMN processed.order_items.item_name IS 'Snapshot of the product or bundle name at time of purchase.';
COMMENT ON COLUMN processed.order_items.quantity IS 'Number of units ordered for this SKU (11+ triggers bulk order rules).';
COMMENT ON COLUMN processed.order_items.unit_price_inr IS 'Unit price in INR at time of purchase (MRP for product, bundle_price_inr for bundle).';
COMMENT ON COLUMN processed.order_items.line_total_inr IS 'Total line amount in INR (unit_price_inr * quantity).';
COMMENT ON COLUMN processed.order_items.batch_code IS 'Manufacturing batch code for the dispatched unit(s), required for P1 adverse reaction and defect/expiry claims.';
