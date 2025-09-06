import argparse, json, psycopg, yaml

def seed_meta(cur,k,v):
    cur.execute("""INSERT INTO seed_meta (key,value) VALUES (%s,%s::jsonb)
                   ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value""",(k,json.dumps(v)))
def add_edge(cur,s,r,d,w=1.0):
    cur.execute("""INSERT INTO edge (src_id,rel,dst_id,weight) VALUES (%s,%s,%s,%s)
                   ON CONFLICT (src_id,rel,dst_id) DO NOTHING""",(s,r,d,w))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--config",required=True)
    ap.add_argument("--manifest",required=True)
    ap.add_argument("--extra_edges",default=None)
    args=ap.parse_args()
    cfg=yaml.safe_load(open(args.config,"r")); dsn=cfg["db"]["dsn"]
    _=json.load(open(args.manifest,"r"))  # reserved for later use
    with psycopg.connect(dsn) as con:
        cur=con.cursor()
        seed_meta(cur,"anchor",{"kappa":"Christ"})
        seed_meta(cur,"inheritance",{
            "trunk":[f"PRAYER:TRUNK:{i:03d}" for i in range(1,49)],
            "branch_carried":[f"PRAYER:BRANCH:{i:03d}" for i in range(61,73)],
            "branch_transitive":[f"PRAYER:BRANCH:{i:03d}" for i in range(49,61)]
        })
        seed_meta(cur,"sentinels",["boundary","cornerstone","season","name","flow","refiner"])
        seed_meta(cur,"scar","SCAR:SOBRIETY:V1")
        for n in range(1,48):
            add_edge(cur,"PRAYER:TRUNK:048","inherits_from",f"PRAYER:TRUNK:{n:03d}",1.0)
        for n in range(49,61):
            add_edge(cur,"PRAYER:BRANCH:061","inherits_from",f"PRAYER:BRANCH:{n:03d}",1.0)
        add_edge(cur,"SCAR:SOBRIETY:V1","witness_of","PRAYER:TRUNK:048",0.7)
        if args.extra_edges:
            extra=yaml.safe_load(open(args.extra_edges,"r"))
            for e in extra.get("edges",[]):
                add_edge(cur,e["src_id"],e["rel"],e["dst_id"],e.get("weight",1.0))
        con.commit(); print("Edges & seed_meta populated.")
if __name__=="__main__": main()
