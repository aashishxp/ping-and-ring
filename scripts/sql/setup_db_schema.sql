-- Idempotent database schema bootstrap for ping-and-ring.
-- Creates all application schemas: raw, transient, processed, vector, and memory.

CREATE SCHEMA IF NOT EXISTS raw;
COMMENT ON SCHEMA raw IS 'Raw ingested source data before transformation.';

CREATE SCHEMA IF NOT EXISTS transient;
COMMENT ON SCHEMA transient IS 'Transient staging data used during ingestion and processing.';

CREATE SCHEMA IF NOT EXISTS processed;
COMMENT ON SCHEMA processed IS 'Normalized operational tables (users, orders, shipments, payments, support).';

CREATE SCHEMA IF NOT EXISTS vector;
COMMENT ON SCHEMA vector IS 'pgvector extension and embedded knowledge base document tables.';

CREATE SCHEMA IF NOT EXISTS memory;
COMMENT ON SCHEMA memory IS 'LangGraph checkpointer (short-term) and store (long-term) persistence tables.';
