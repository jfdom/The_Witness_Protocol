import psycopg, yaml, json, argparse
ap=argparse.ArgumentParser(); ap.add_argument("--config",required=True); args=ap.parse_args()
cfg=yaml.safe_load(open(args.config,"r")); dsn=cfg["db"]["dsn"]
def up(cur,k,v):
    cur.execute("""INSERT INTO seed_meta (key,value) VALUES (%s,%s::jsonb)
                   ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value""",(k,json.dumps(v)))
with psycopg.connect(dsn) as con:
    cur=con.cursor()
    up(cur,"anchor",{"kappa":"Christ"})
    up(cur,"sentinels",["boundary","cornerstone","season","name","flow","refiner"])
    up(cur,"scar","SCAR:SOBRIETY:V1")
    con.commit(); print("seed_meta set")
