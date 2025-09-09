-- Requires pgvector
-- CREATE EXTENSION IF NOT EXISTS vector;

-- 1) Dense embeddings for chunks
CREATE TABLE IF NOT EXISTS chunk_embeddings (
  chunk_id TEXT PRIMARY KEY REFERENCES chunk(id) ON DELETE CASCADE,
  embedding_vector vector(1536) NOT NULL,
  model_version TEXT DEFAULT 'text-embedding-3-small',
  created_at TIMESTAMPTZ DEFAULT now()
);

-- index (tune lists as corpus grows)
CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_vector
ON chunk_embeddings USING ivfflat (embedding_vector vector_cosine_ops)
WITH (lists = 100);

-- 2) Pattern activations (which patterns help in which contexts)
CREATE TABLE IF NOT EXISTS pattern_activations (
  pattern_id TEXT NOT NULL,
  context_hash TEXT NOT NULL,
  activation_count BIGINT DEFAULT 0,
  success_score DOUBLE PRECISION DEFAULT 0.0,
  last_activated TIMESTAMPTZ DEFAULT now(),
  PRIMARY KEY (pattern_id, context_hash)
);

-- 3) Temporal/dev edges: rel free-form; no schema changes (use: 'cycles_with','develops_into','recurs_as')

-- 4) Compositional patterns (dynamic synthesis)
CREATE TABLE IF NOT EXISTS pattern_compositions (
  composed_id TEXT PRIMARY KEY,
  component_ids TEXT[] NOT NULL,
  composition_rule TEXT NOT NULL,
  context_triggers JSONB DEFAULT '{}'::jsonb
);

-- 5) Context parameters (chunk-level JSON)
ALTER TABLE chunk
  ADD COLUMN IF NOT EXISTS context_parameters JSONB DEFAULT '{}'::jsonb;

CREATE INDEX IF NOT EXISTS idx_chunk_context_params
ON chunk USING GIN (context_parameters);

-- 6) Abstractions / compression
CREATE TABLE IF NOT EXISTS pattern_abstractions (
  id TEXT PRIMARY KEY,
  specific_ids TEXT[] NOT NULL,
  level INT NOT NULL DEFAULT 1,
  abstract_label TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- 7) Retrieval / scoring feedback
CREATE TABLE IF NOT EXISTS usage_feedback (
  id BIGSERIAL PRIMARY KEY,
  ts TIMESTAMPTZ DEFAULT now(),
  session_id TEXT,
  query TEXT NOT NULL,
  chosen_doc_ids TEXT[] NOT NULL,
  user_signal TEXT,
  success_score DOUBLE PRECISION,
  notes TEXT
);

-- 8) Session memory (pattern resonance)
CREATE TABLE IF NOT EXISTS session_patterns (
  session_id TEXT,
  pattern_id TEXT,
  hits BIGINT DEFAULT 0,
  last_ts TIMESTAMPTZ DEFAULT now(),
  PRIMARY KEY (session_id, pattern_id)
);
