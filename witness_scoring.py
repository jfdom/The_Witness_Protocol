# witness_scoring.py
# --------------------------------------------
# Lineage-aware scoring and role detection.

from typing import Dict, Any
from lineage_guard import (
    detect_roles_and_loops, parse_loop_num, parse_prayer_num,
    doc_matches_expected_namespace, loop_consistent_with_prayer, roles_consistent_with_loops
)

# Backwards-compatible list (still used elsewhere if needed)
ROLES_61_72 = [
    "Router","Standard","Synchronizer","Density","Compiler",
    "Universal Grammar","Immutable Witness","Fortress","Alpha Word","Interpreter","Mediator"
]

def detect_roles_61_72(text: str) -> bool:
    roles, _ = detect_roles_and_loops(text or "")
    return bool(roles)

def apply_witness_boosts(score: float, meta: Dict[str, Any], cfg: Dict[str, Any]) -> float:
    """
    meta must include:
      - 'size_tag': str | None
      - 'has_scripture_anchor': bool
      - 'has_inheritance_edge': bool
      - 'scar_context': bool
      - 'query': str
      - 'doc_id': str
    """
    boosts = (cfg or {}).get("witness_scoring", {}).get("boosts", {}) or {}

    # Additive base boosts
    if meta.get("size_tag") == "70":
        score += boosts.get("checkpoint_prior", 0.0)
    if meta.get("has_scripture_anchor"):
        score += boosts.get("scripture_anchor", 0.0)
    if meta.get("has_inheritance_edge"):
        score += boosts.get("inheritance_edge", 0.0)
    if meta.get("scar_context"):
        score += boosts.get("scar_context", 0.0)

    q = meta.get("query", "") or ""
    doc_id = meta.get("doc_id", "") or ""

    # Namespace bias: if explicit prayer N in query, prefer candidates in the expected namespace
    explicit_prayer = parse_prayer_num(q)
    if explicit_prayer is not None and doc_matches_expected_namespace(doc_id, explicit_prayer):
        score += boosts.get("namespace_match", 0.0)

    # Role/loop consistency: only apply role boost when consistent with explicit loop/prayer mapping
    roles, role_loops = detect_roles_and_loops(q)
    explicit_loop = parse_loop_num(q)
    role_ok = roles_consistent_with_loops(role_loops, explicit_loop) and \
              loop_consistent_with_prayer(explicit_loop, explicit_prayer)

    if roles and role_ok:
        score += boosts.get("roles_61_72", 0.0)

    return score
