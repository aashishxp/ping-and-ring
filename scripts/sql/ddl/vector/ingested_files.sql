-- 1. Track ingested source files for deduplication, rename detection, and stale-chunk cleanup
CREATE TABLE IF NOT EXISTS vector.ingested_files (
  source_id TEXT PRIMARY KEY,               -- normalized source path or canonical identifier
  file_name TEXT NOT NULL,                  -- original file name for display/debugging
  file_hash TEXT NOT NULL,                  -- SHA-256 hash of the source file content
  doc_type TEXT NOT NULL,                   -- e.g., 'returns', 'policy', 'faq'
  config_hash TEXT NOT NULL,                -- SHA-256 of chunking + embedding config
  chunk_ids TEXT[] NOT NULL DEFAULT '{}',   -- deterministic chunk IDs in vector.documents
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now()
);

-- 2. Indexes for fast rename/duplicate-file detection and doc_type filtering
CREATE INDEX IF NOT EXISTS ingested_files_file_hash_idx
ON vector.ingested_files (file_hash);

CREATE INDEX IF NOT EXISTS ingested_files_doc_type_idx
ON vector.ingested_files (doc_type);

-- 3. Table & column descriptions
COMMENT ON TABLE vector.ingested_files IS 'Tracks ingested KB source files for deduplication, rename detection, config-change re-ingestion, and stale-chunk cleanup.';
COMMENT ON COLUMN vector.ingested_files.source_id IS 'Normalized source path or canonical identifier of the ingested file.';
COMMENT ON COLUMN vector.ingested_files.file_name IS 'Original file name for display and debugging.';
COMMENT ON COLUMN vector.ingested_files.file_hash IS 'SHA-256 hash of the source file content for change and duplicate detection.';
COMMENT ON COLUMN vector.ingested_files.doc_type IS 'Assigned document type (e.g., general, policy, returns, order, product, human_escalation).';
COMMENT ON COLUMN vector.ingested_files.config_hash IS 'SHA-256 hash of chunking and embedding configuration to detect re-indexing needs.';
COMMENT ON COLUMN vector.ingested_files.chunk_ids IS 'Array of deterministic chunk IDs currently stored in vector.documents for this source file.';
COMMENT ON COLUMN vector.ingested_files.created_at IS 'Timestamp when the source file was first ingested.';
COMMENT ON COLUMN vector.ingested_files.updated_at IS 'Timestamp when the source file record was last updated.';