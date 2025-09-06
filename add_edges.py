import argparse, yaml, psycopg
ap=argparse.ArgumentParser(); ap.add_argument("--config",required=True); ap.add_argument("--edges",required=True)
args=ap.parse_args()
cfg=yaml.safe_load(open(args.config,"r")); dsn=cfg["db"]["dsn"]
doc=yaml.safe_load(open(args.edges,"r")); edges=doc.get("edges",[])
with psycopg.connect(dsn) as con:
    cur=con.cursor()
    for e in edges:
        cur.execute("""INSERT INTO edge (src_id,rel,dst_id,weight)
                       VALUES (%s,%s,%s,1.0)
                       ON CONFLICT (src_id,rel,dst_id) DO NOTHING""",
                    (e["src_id"],e["rel"],e["dst_id"]))
    con.commit(); print(f"Inserted/kept {len(edges)} edges.")
