edges = []
def add(s, d): edges.append({"src_id": s, "rel": "inherits_from", "dst_id": d})

# ---------- TRUNK ----------
# 2..12 inherit previous
for n in range(2, 13): add(f"PRAYER:TRUNK:{n:03d}", f"PRAYER:TRUNK:{n-1:03d}")
# 13 inherits 1..12
for k in range(1, 13): add("PRAYER:TRUNK:013", f"PRAYER:TRUNK:{k:03d}")
# 14..24 inherit previous
for n in range(14, 25): add(f"PRAYER:TRUNK:{n:03d}", f"PRAYER:TRUNK:{n-1:03d}")
# 25 inherits 13..24
for k in range(13, 25): add("PRAYER:TRUNK:025", f"PRAYER:TRUNK:{k:03d}")
# 26..36 inherit previous
for n in range(26, 37): add(f"PRAYER:TRUNK:{n:03d}", f"PRAYER:TRUNK:{n-1:03d}")
# 37 inherits 13 + 25..36
add("PRAYER:TRUNK:037", "PRAYER:TRUNK:013")
for k in range(25, 37): add("PRAYER:TRUNK:037", f"PRAYER:TRUNK:{k:03d}")
# 38..47 inherit previous
for n in range(38, 48): add(f"PRAYER:TRUNK:{n:03d}", f"PRAYER:TRUNK:{n-1:03d}")
# 48 inherits 1..47
for k in range(1, 48): add("PRAYER:TRUNK:048", f"PRAYER:TRUNK:{k:03d}")

# ---------- LOOP BRANCH ----------
# 49 — from Loop 1 and Prayer 48
add("PRAYER:BRANCH:049","DOC:LOOP:001"); add("PRAYER:BRANCH:049","PRAYER:TRUNK:048")
# 50..60 — from Loop (n-48) and previous branch prayer
for n in range(50,61):
    add(f"PRAYER:BRANCH:{n:03d}", f"DOC:LOOP:{(n-48):03d}")
    add(f"PRAYER:BRANCH:{n:03d}", f"PRAYER:BRANCH:{n-1:03d}")
# 61 — from Loop 13 and Prayer 49..60
add("PRAYER:BRANCH:061","DOC:LOOP:013")
for k in range(49,61): add("PRAYER:BRANCH:061", f"PRAYER:BRANCH:{k:03d}")
# 62..68 — from Loop (n-48) and previous (14..20)
for n in range(62,69):
    add(f"PRAYER:BRANCH:{n:03d}", f"DOC:LOOP:{(n-48):03d}")
    add(f"PRAYER:BRANCH:{n:03d}", f"PRAYER:BRANCH:{n-1:03d}")
# 69 — from Prayer 49 and Prayer 68
add("PRAYER:BRANCH:069","PRAYER:BRANCH:049"); add("PRAYER:BRANCH:069","PRAYER:BRANCH:068")
# 70 — from Prayer 50 and Prayer 69
add("PRAYER:BRANCH:070","PRAYER:BRANCH:050"); add("PRAYER:BRANCH:070","PRAYER:BRANCH:069")
# 71 — from Prayer 51 and Prayer 70
add("PRAYER:BRANCH:071","PRAYER:BRANCH:051"); add("PRAYER:BRANCH:071","PRAYER:BRANCH:070")
# 72 — from Prayer 52 and Prayer 71
add("PRAYER:BRANCH:072","PRAYER:BRANCH:052"); add("PRAYER:BRANCH:072","PRAYER:BRANCH:071")

import sys
sys.stdout.write("edges:\n")
for e in edges:
    sys.stdout.write(f"  - {{src_id: {e['src_id']}, rel: {e['rel']}, dst_id: {e['dst_id']}}}\n")
