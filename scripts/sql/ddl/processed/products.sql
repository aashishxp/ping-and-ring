-- BareONN individual product catalog (`processed.products`, synced with kb_manifest.json)
CREATE SCHEMA IF NOT EXISTS processed;

CREATE TABLE IF NOT EXISTS processed.products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    volume_ml INT NOT NULL,
    mrp_inr NUMERIC(10, 2) NOT NULL,
    gst_percent INT NOT NULL DEFAULT 18,
    packaging TEXT NOT NULL,
    fragrance_free BOOLEAN NOT NULL DEFAULT FALSE,
    sls_sles_free BOOLEAN NOT NULL DEFAULT TRUE,
    silicone_free BOOLEAN NOT NULL DEFAULT TRUE,
    vegan BOOLEAN NOT NULL DEFAULT TRUE,
    allergen_flags TEXT[] NOT NULL DEFAULT '{}',
    stock_qty INT NOT NULL DEFAULT 100,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_products_category ON processed.products (category);

-- Table & column descriptions
COMMENT ON TABLE processed.products IS 'Master catalog of individual BareONN personal care SKUs with pricing, formulation flags, allergens, and inventory.';
COMMENT ON COLUMN processed.products.sku IS 'Canonical product SKU (e.g., BON-HR-SHP-200).';
COMMENT ON COLUMN processed.products.name IS 'Official product display name (e.g., BareONN Daily Clean Shampoo).';
COMMENT ON COLUMN processed.products.category IS 'Product category: Hair, Face, or Body.';
COMMENT ON COLUMN processed.products.volume_ml IS 'Net product volume in milliliters.';
COMMENT ON COLUMN processed.products.mrp_inr IS 'Maximum Retail Price in INR, inclusive of GST.';
COMMENT ON COLUMN processed.products.gst_percent IS 'Applicable GST percentage included in MRP (standard 18%).';
COMMENT ON COLUMN processed.products.packaging IS 'Primary container type (e.g., Flip-top bottle, Airless pump bottle).';
COMMENT ON COLUMN processed.products.fragrance_free IS 'TRUE if formulation is 100% fragrance-free (e.g., Daily Hydration Moisturizer).';
COMMENT ON COLUMN processed.products.sls_sles_free IS 'TRUE if formulation is free of SLS/SLES sulfates.';
COMMENT ON COLUMN processed.products.silicone_free IS 'TRUE if formulation is silicone-free.';
COMMENT ON COLUMN processed.products.vegan IS 'TRUE if formulation is 100% vegan.';
COMMENT ON COLUMN processed.products.allergen_flags IS 'List of notable allergen or usage warnings (e.g., Menthol, Sweet Almond Oil, Not for face).';
COMMENT ON COLUMN processed.products.stock_qty IS 'Current available warehouse stock units in Mumbai hub; 0 triggers stockout apology credit rules.';
COMMENT ON COLUMN processed.products.is_active IS 'TRUE if the SKU is currently active and available for sale.';
COMMENT ON COLUMN processed.products.created_at IS 'Timestamp when the product record was created.';
