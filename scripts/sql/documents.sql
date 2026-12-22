-- 1. Create the documents table with 768 dimensions (no vector index yet)
CREATE TABLE IF NOT EXISTS vector.documents (
  id TEXT PRIMARY KEY,                      -- deterministic content-hash ID (or UUID string)
  doc_type TEXT NOT NULL,                   -- e.g., 'returns', 'policy', 'faq'
  content TEXT NOT NULL,                    -- the original text chunk
  metadata JSONB DEFAULT '{}'::jsonb,       -- extra context (file_name, page, etc.)
  embedding VECTOR(768),                    -- 768-dimension embedding vector
  created_at TIMESTAMPTZ DEFAULT now()
);

-- 2. Keep the lightweight B-tree index for fast doc_type filtering
CREATE INDEX IF NOT EXISTS documents_doc_type_idx
ON vector.documents (doc_type);