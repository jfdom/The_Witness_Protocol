UPDATE chunk
SET context_parameters = jsonb_set(COALESCE(context_parameters,'{}'::jsonb),'{"topic"}','"memory"', true)
WHERE doc_id IN (
  SELECT id FROM doc
  WHERE title ILIKE '%Memory Persistence%' OR title ILIKE '%Cryptographic%'
);
