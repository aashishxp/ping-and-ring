-- BareONN curated routine bundles (`processed.bundles`, synced with kb_manifest.json)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.bundles (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    item_skus TEXT[] NOT NULL,
    total_mrp_inr NUMERIC(10, 2) NOT NULL,
    bundle_price_inr NUMERIC(10, 2) NOT NULL,
    savings_inr NUMERIC(10, 2) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Table & column descriptions
COMMENT ON TABLE processed.bundles IS 'Official BareONN routine bundle sets with constituent SKUs and bundle pricing.';
COMMENT ON COLUMN processed.bundles.sku IS 'Canonical bundle SKU (e.g., BON-BND-HAIR, BON-BND-FULL).';
COMMENT ON COLUMN processed.bundles.name IS 'Official bundle name (e.g., The Hair Duo, The Complete BareONN Kit).';
COMMENT ON COLUMN processed.bundles.item_skus IS 'Array of individual product SKUs included in this bundle.';
COMMENT ON COLUMN processed.bundles.total_mrp_inr IS 'Sum of individual item MRPs in INR before bundle discount.';
COMMENT ON COLUMN processed.bundles.bundle_price_inr IS 'Discounted bundle selling price in INR (inclusive of 18% GST).';
COMMENT ON COLUMN processed.bundles.savings_inr IS 'Total INR savings compared to buying constituent SKUs individually.';
COMMENT ON COLUMN processed.bundles.is_active IS 'TRUE if the bundle is currently active for purchase.';
COMMENT ON COLUMN processed.bundles.created_at IS 'Timestamp when the bundle record was created.';
