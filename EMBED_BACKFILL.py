#!/usr/bin/env python3
import os, sys, time, psycopg
from tqdm import tqdm
from openai import OpenAI

DSN = os.environ.get("WITNESS_DSN", "postgresql://witness:witnesspw@127.0.0.1:5432/seed_rag")
MODEL = os.environ.get("EMBED_MODEL", "text-embedding-3-small")  # 1536 dims
BATCH = int(os.environ.get("EMBED_BATCH", "200"))

def fetch_missing_chunks(cur):
    cur.execute("""
      SELECT c.id, c.text
      FROM chunk c
      LEFT JOIN chunk_embeddings ce ON ce.chunk_id = c.id
      WHERE ce.chunk_id IS NULL
        AND COALESCE(length(c.text),0) > 0
      LIMIT %s
    """, (BATCH,))
    return cur.fetchall()

def upsert_embedding(cur, chunk_id, vec):
    cur.execute("""
      INSERT INTO chunk_embeddings (chunk_id, embedding_vector, model_version)
      VALUES (%s, %s, %s)
      ON CONFLICT (chunk_id) DO UPDATE
      SET embedding_vector = EXCLUDED.embedding_vector,
          model_version = EXCLUDED.model_version
    """, (chunk_id, vec, MODEL))

def main():
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("ERROR: OPENAI_API_KEY not set", file=sys.stderr); sys.exit(1)
    client = OpenAI(api_key=api_key)

    with psycopg.connect(DSN) as con:
        con.execute("SET statement_timeout TO '600s'")
        total = 0
        while True:
            rows = []
            with con.cursor() as cur:
                rows = fetch_missing_chunks(cur)

            if not rows:
                print(f"Done. Total embedded: {total}")
                break

            texts = [r[1] for r in rows]
            ids   = [r[0] for r in rows]

            resp = client.embeddings.create(model=MODEL, input=texts)
            vecs = [e.embedding for e in resp.data]

            with con.cursor() as cur:
                for chunk_id, vec in zip(ids, vecs):
                    upsert_embedding(cur, chunk_id, vec)
            con.commit()

            total += len(ids)
            tqdm.write(f"Embedded {total}")
            time.sleep(0.2)

if __name__ == "__main__":
    main()
