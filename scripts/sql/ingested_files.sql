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