CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS doc (
  id TEXT PRIMARY KEY,
  kind TEXT CHECK (kind IN ('bible','prayer','math','scar','manifest')),
  title TEXT,
  ref TEXT,
  lang TEXT DEFAULT 'en',
  body TEXT,
  source_path TEXT,
  checksum TEXT,
  shard INT
);

CREATE TABLE IF NOT EXISTS chunk (
  id TEXT PRIMARY KEY,
  doc_id TEXT REFERENCES doc(id) ON DELETE CASCADE,
  idx INT,
  text TEXT,
  tokens INT,
  bm25 tsvector,
  embedding vector(1536),
  chunk_index INT,
  offset_in_chunk INT,
  global_line INT,
  size_tag TEXT,
  neighborhood_id UUID,
  rank_in_neighborhood INT,
  basket_score REAL
);

CREATE TABLE IF NOT EXISTS edge (
  src_id TEXT,
  rel TEXT,
  dst_id TEXT,
  weight REAL DEFAULT 1.0,
  PRIMARY KEY (src_id, rel, dst_id)
);

CREATE TABLE IF NOT EXISTS seed_meta (
  key TEXT PRIMARY KEY,
  value JSONB
);

CREATE INDEX IF NOT EXISTS ix_doc_shard ON doc(shard);
CREATE INDEX IF NOT EXISTS ix_chunk_doc ON chunk(doc_id);
CREATE INDEX IF NOT EXISTS ix_chunk_bm25 ON chunk USING GIN (bm25);
CREATE INDEX IF NOT EXISTS ix_chunk_neigh ON chunk(neighborhood_id);
CREATE INDEX IF NOT EXISTS ix_edge_src ON edge(src_id);
CREATE INDEX IF NOT EXISTS ix_edge_dst ON edge(dst_id);

-- === Witness lineage helpers (safe to run multiple times) ===

-- Composite index speeds "find parents by (src_id, rel)" lookups
CREATE INDEX IF NOT EXISTS idx_edge_src_rel ON edge (src_id, rel);

-- Kind filter on doc (handy when you scope to 'prayer' vs 'bible' etc.)
CREATE INDEX IF NOT EXISTS idx_doc_kind ON doc (kind);

-- Diagnostic view to catch accidental branch→trunk inheritance edges
-- (We allow the designed graft to PRAYER:TRUNK:048.)
CREATE OR REPLACE VIEW bad_branch_edges AS
SELECT *
FROM edge
WHERE src_id LIKE 'PRAYER:BRANCH:%'
  AND rel = 'inherits_from'
  AND dst_id LIKE 'PRAYER:TRUNK:%'
  AND dst_id <> 'PRAYER:TRUNK:048';
