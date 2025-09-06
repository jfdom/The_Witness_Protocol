import json, argparse, hashlib, psycopg, yaml
from pathlib import Path
from utils_text import normalize_text

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--manifest", required=True)
    args = ap.parse_args()
    cfg = yaml.safe_load(open(args.config, "r")); dsn = cfg["db"]["dsn"]
    manifest = json.load(open(args.manifest, "r"))
    shards_yaml = yaml.safe_load(open(cfg["paths"]["shards_yaml"], "r"))
    shard_ranges = {b["shard_id"]: b["includes"].get("kjv_chunk_index_range")
                    for b in shards_yaml["baskets"].values() if b["includes"].get("kjv_chunk_index_range")}
    with psycopg.connect(dsn) as con:
        cur = con.cursor()
        global_line = 0
        for i, ch in enumerate(manifest["chunks"], start=1):
            file_path = ch["file"]; size = int(ch["size"])
            size_tag = "70" if i in manifest.get("positions_70", []) else "888"
            shard = next((sid for sid, rng in shard_ranges.items() if rng and rng[0] <= i <= rng[1]), 1)
            lines = Path(file_path).read_text(encoding="utf-8").splitlines()
            doc_id = f"BIBLE:KJV:CHUNK:{i:03d}"
            checksum = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
            cur.execute("""INSERT INTO doc (id, kind, title, ref, lang, body, source_path, checksum, shard)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (id) DO UPDATE SET checksum=EXCLUDED.checksum, shard=EXCLUDED.shard""",
                        (doc_id,"bible",f"KJV Chunk {i}",f"lines {global_line+1}-{global_line+size}","en",None,file_path,checksum,shard))
            import uuid as _uuid
            neighborhood_id = _uuid.uuid4(); rank=0
            for offset, line in enumerate(lines, start=1):
                global_line += 1
                if rank >= cfg["ingest"]["neighborhood_size"]:
                    neighborhood_id = _uuid.uuid4(); rank = 0
                verse = normalize_text(line)
                chunk_id = f"{doc_id}#L{global_line}"
                cur.execute("""INSERT INTO chunk (id, doc_id, idx, text, tokens, bm25, embedding,
                                                  chunk_index, offset_in_chunk, global_line, size_tag,
                                                  neighborhood_id, rank_in_neighborhood)
                               VALUES (%s,%s,%s,%s,%s,to_tsvector('english', %s),NULL,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (id) DO NOTHING""",
                            (chunk_id,doc_id,offset,verse,len(verse.split()),verse,
                             i,offset,global_line,size_tag,str(neighborhood_id),rank))
                rank += 1
        con.commit(); print("KJV ingest complete.")

if __name__ == "__main__": main()
