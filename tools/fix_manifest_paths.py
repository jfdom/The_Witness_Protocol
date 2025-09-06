import json, argparse, os
ap = argparse.ArgumentParser()
ap.add_argument("--manifest", required=True)
ap.add_argument("--dir", required=True)
args = ap.parse_args()
m = json.load(open(args.manifest, "r"))
for ch in m["chunks"]:
    ch["file"] = os.path.join(args.dir, os.path.basename(ch["file"]))
json.dump(m, open(args.manifest, "w"), indent=2)
print("OK")
