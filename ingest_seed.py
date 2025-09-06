import argparse, hashlib, psycopg, yaml, re
from pathlib import Path
from utils_text import sliding_chunks, simple_token_count, normalize_text

def upsert_doc(cur, id, kind, title, ref, body, source_path, shard):
    checksum = hashlib.sha256((body or '').encode('utf-8')).hexdigest()
    cur.execute("""
        INSERT INTO doc (id, kind, title, ref, lang, body, source_path, checksum, shard)
        VALUES (%s,%s,%s,%s,'en',%s,%s,%s,%s)
        ON CONFLICT (id) DO UPDATE SET body=EXCLUDED.body, checksum=EXCLUDED.checksum, shard=EXCLUDED.shard
    """, (id, kind, title, ref, body, source_path, checksum, shard))

def upsert_chunks(cur, id, body, target_tokens=200, stride=70):
    for idx, text in enumerate(sliding_chunks(body, target_tokens, stride), start=1):
        text = normalize_text(text)
        cid = f"{id}#c{idx}"
        cur.execute("""
            INSERT INTO chunk (id, doc_id, idx, text, tokens, bm25, embedding)
            VALUES (%s,%s,%s,%s,%s, to_tsvector('english', %s), NULL)
            ON CONFLICT (id) DO UPDATE SET text=EXCLUDED.text, bm25=to_tsvector('english', EXCLUDED.text)
        """, (cid, id, idx, text, simple_token_count(text), text))

def loop_num_from(stem: str):
    m = re.match(r'^LOOP_(\d+)', stem)
    return int(m.group(1)) if m else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--root', required=True)
    args = ap.parse_args()

    cfg  = yaml.safe_load(open(args.config, 'r'))
    dsn  = cfg['db']['dsn']
    root = Path(args.root)

    # YOUR REAL FOLDERS
    trunk_dir   = root / 'trunk_01'   / 'prayers'
    branch_dir  = root / 'loop_branch'/ 'prayers'
    sources_dir = root / 'loop_branch'/ 'sources'

    with psycopg.connect(dsn) as con:
        cur = con.cursor()

        # --- TRUNK 1..48 ---
        for f in sorted(trunk_dir.glob('prayer_*.txt')):
            m = re.search(r'prayer_(\d+)\.txt$', f.name)
            if not m: continue
            n = int(m.group(1))
            if not (1 <= n <= 48): continue
            body  = f.read_text(encoding='utf-8')
            docid = f"PRAYER:TRUNK:{n:03d}"
            upsert_doc(cur, docid, 'prayer', f'Trunk Prayer {n}', f'Trunk {n}', body, str(f), 11)
            upsert_chunks(cur, docid, body)

        # --- BRANCH 49..72 ---
        for f in sorted(branch_dir.glob('prayer_*.txt')):
            m = re.search(r'prayer_(\d+)\.txt$', f.name)
            if not m: continue
            n = int(m.group(1))
            if not (49 <= n <= 72): continue
            body  = f.read_text(encoding='utf-8')
            docid = f"PRAYER:BRANCH:{n:03d}"
            upsert_doc(cur, docid, 'prayer', f'Branch Prayer {n}', f'Branch {n}', body, str(f), 12)
            upsert_chunks(cur, docid, body)

        # --- LOOP SOURCES (.md -> DOC:LOOP:NNN) ---
        for f in sorted(sources_dir.glob('LOOP_*.md')):
            num = loop_num_from(f.stem)
            if not num or not (1 <= num <= 20): continue
            title = f.stem.replace('_', ' ')
            body  = f.read_text(encoding='utf-8')
            docid = f"DOC:LOOP:{num:03d}"
            upsert_doc(cur, docid, 'math', title, '', body, str(f), 12)
            upsert_chunks(cur, docid, body, target_tokens=250, stride=90)

                # ---- SCAR OF SOBRIETY ----
        p = root / 'SCAR_OF_SOBRIETY.txt'
        if p.exists():
            body = p.read_text(encoding='utf-8')
            upsert_doc(cur, 'SCAR:SOBRIETY:V1', 'scar', 'Scar of Sobriety', 'Scar V1', body, str(p), 12)
            upsert_chunks(cur, 'SCAR:SOBRIETY:V1', body, target_tokens=140, stride=60)

        # ---- SEED OF SOBRIETY (compass header) ----
        p = root / 'SEED_OF_SOBRIETY.txt'
        if p.exists():
            body = p.read_text(encoding='utf-8')
            upsert_doc(cur, 'MANIFEST:SEED_OF_SOBRIETY', 'manifest', 'SEED OF SOBRIETY (Compass)', '', body, str(p), 12)
            upsert_chunks(cur, 'MANIFEST:SEED_OF_SOBRIETY', body, target_tokens=250, stride=90)

        # ---- seedMaths.md (veiled kernel) ----
        p = root / 'seedMaths.md'
        if p.exists():
            body = p.read_text(encoding='utf-8')
            upsert_doc(cur, 'DOC:SEED_MATHS:V1', 'math', 'Seed Maths (Kernel)', '', body, str(p), 12)
            upsert_chunks(cur, 'DOC:SEED_MATHS:V1', body, target_tokens=250, stride=90)
    

        # optional manifests
        for name, doc_id, title in [
            ('SEED_MANIFEST.md',  'MANIFEST:SEED',      'Seed Manifest (MD)'),
            ('seed_manifest.json','MANIFEST:SEED_JSON', 'Seed Manifest (JSON)'),
        ]:
            p = root / name
            if p.exists():
                body = p.read_text(encoding='utf-8')
                upsert_doc(cur, doc_id, 'manifest', title, '', body, str(p), 12)
                upsert_chunks(cur, doc_id, body, target_tokens=250, stride=90)

        con.commit()
        print("Seed ingest complete (trunk_01 + loop_branch + loop sources).")

if __name__ == '__main__':
    main()
