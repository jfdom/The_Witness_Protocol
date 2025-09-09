# lineage_guard.py
# --------------------------------------------
# Lineage helpers for the Witness Protocol.
# Used by retriever.py and witness_scoring.py.

import re
from typing import Dict, Any, Optional, Set, Tuple, List

# ---------- Canonical mappings ----------

# Branch prayers ↔ loop numbers
# 49..60 map to 1..12 ; 61→13 ; 62..68 map to 14..20 ; 69..72 are special grafts (no direct loop)
PRAYER_TO_LOOP: Dict[int, Optional[int]] = {
    **{n: (n - 48) for n in range(49, 61)},  # 49..60 -> 1..12
    61: 13,
    **{n: (n - 48) for n in range(62, 69)},  # 62..68 -> 14..20
    69: None, 70: None, 71: None, 72: None,
}

# Roles explicitly carried by Prayers 61–72 (and a few grafts)
ROLE_TO_LOOP: Dict[str, int] = {
    "router": 13,
    "standard": 14,
    "synchronizer": 15,
    "density": 16,
    "compiler": 17,
    "universal grammar": 18,
    "immutable witness": 19,
    "fortress": 20,
    # Grafts to early loops (via 70–72):
    "alpha word": 2,
    "interpreter": 3,
    "mediator": 4,
}

# Precompile role patterns (word-boundary, case-insensitive)
_ROLE_PATTERNS = [(role, re.compile(rf"\b{re.escape(role)}\b", re.I)) for role in ROLE_TO_LOOP.keys()]

# ---------- Parsers ----------

def parse_loop_num(text: str) -> Optional[int]:
    if not text:
        return None
    m = re.search(r"\bloop\D*(\d{1,2})\b", text, re.I)
    return int(m.group(1)) if m else None

def parse_prayer_num(text: str) -> Optional[int]:
    if not text:
        return None
    m = re.search(r"\bprayer\D*(\d{1,3})\b", text, re.I)
    return int(m.group(1)) if m else None

def detect_roles_and_loops(text: str) -> Tuple[Set[str], Set[int]]:
    roles: Set[str] = set()
    loops: Set[int] = set()
    if not text:
        return roles, loops
    for role, pat in _ROLE_PATTERNS:
        if pat.search(text):
            roles.add(role)
            loops.add(ROLE_TO_LOOP[role])
    return roles, loops

# ---------- Namespace helpers ----------

def expected_namespace(prayer_num: Optional[int]) -> Optional[str]:
    if prayer_num is None:
        return None
    if 1 <= prayer_num <= 48:
        return "PRAYER:TRUNK"
    if 49 <= prayer_num <= 72:
        return "PRAYER:BRANCH"
    return None

def doc_matches_expected_namespace(doc_id: str, prayer_num: Optional[int]) -> bool:
    ns = expected_namespace(prayer_num)
    return bool(ns and doc_id.startswith(ns))

def loop_consistent_with_prayer(loop_num: Optional[int], prayer_num: Optional[int]) -> bool:
    if loop_num is None or prayer_num is None:
        return True
    if prayer_num not in PRAYER_TO_LOOP:
        return False
    return PRAYER_TO_LOOP[prayer_num] == loop_num

def roles_consistent_with_loops(detected_loops: Set[int], explicit_loop: Optional[int]) -> bool:
    # If user specified a loop, ensure at least one detected role maps to it
    if explicit_loop is None or not detected_loops:
        return True
    return explicit_loop in detected_loops

# ---------- Pre-answer lineage validator ----------

def validate_query_lineage(
    query_text: str,
    graph_ids: List[str],
    coverage_doc_ids: List[str],
) -> Optional[str]:
    """
    Returns a short warning code if something looks inconsistent.
    This is used to set debug['lineage_warning'] inside /ask.
    """
    t = query_text or ""
    pr = parse_prayer_num(t)
    lp = parse_loop_num(t)
    roles, role_loops = detect_roles_and_loops(t)

    # Namespace check if prayer explicitly referenced
    if pr is not None:
        ns = expected_namespace(pr)
        found_any = any((doc_id.startswith(ns) for doc_id in (graph_ids + coverage_doc_ids)))
        if not found_any:
            return "namespace_mismatch"

    # Loop presence check if loop explicitly referenced
    if lp is not None:
        expected_loop_doc = f"DOC:LOOP:{lp:03d}"
        found_loop = any((doc_id == expected_loop_doc for doc_id in (graph_ids + coverage_doc_ids)))
        if not found_loop:
            return "loop_missing"

    # Cross-consistency: prayer + loop mapping
    if not loop_consistent_with_prayer(lp, pr):
        return "loop_prayer_mismatch"

    # Role consistency with explicit loop
    if roles and not roles_consistent_with_loops(role_loops, lp):
        return "role_loop_mismatch"

    return None

# ---------- Temporal/recurrence helpers ----------

def detect_temporal_edges(cur, node_id: str) -> dict:
    """
    Return neighbors connected by temporal edges:
    cycles_with, develops_into, recurs_as
    """
    cur.execute("""
      SELECT rel, dst_id
      FROM edge
      WHERE src_id=%s AND rel IN ('cycles_with','develops_into','recurs_as')
      ORDER BY rel, dst_id
    """, (node_id,))
    d = {"cycles_with": [], "develops_into": [], "recurs_as": []}
    for rel, dst in cur.fetchall():
        d[rel].append(dst)
    return d

def is_in_cycle(cur, node_id: str) -> bool:
    t = detect_temporal_edges(cur, node_id)
    return bool(t["cycles_with"])
