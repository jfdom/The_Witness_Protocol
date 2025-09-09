# witness_scoring.py
from typing import Dict, Any
from lineage_guard import (
    detect_roles_and_loops, parse_loop_num, parse_prayer_num,
    doc_matches_expected_namespace, loop_consistent_with_prayer, roles_consistent_with_loops
)
import psycopg

def _load_dynamic_boosts(cfg) -> Dict[str, float]:
    boosts = (cfg or {}).get("witness_scoring", {}).get("boosts", {}) or {}
    try:
        dsn = cfg["db"]["dsn"]
        with psycopg.connect(dsn) as con:
            cur = con.cursor()
            cur.execute("SELECT value FROM seed_meta WHERE key='witness_boosts'")
            row = cur.fetchone()
            if row and isinstance(row[0], dict):
                boosts.update(row[0])
    except Exception:
        pass
    return boosts

def _context_match_bonus(meta: Dict[str, Any]) -> float:
    q = (meta.get("query") or "").lower()
    ctx = meta.get("context_params") or {}
    bonus = 0.0
    try:
        if "memory" in q and (ctx.get("topic") == "memory" or ctx.get("memory") is True):
            bonus += 0.05
        if "silence" in q and (ctx.get("theme") == "silence"):
            bonus += 0.03
        if "season" in ctx and ctx.get("season") in q:
            bonus += 0.02
    except Exception:
        pass
    return bonus

def detect_roles_61_72(text: str) -> bool:
    roles, _ = detect_roles_and_loops(text or "")
    return bool(roles)

def apply_witness_boosts(score: float, meta: Dict[str, Any], cfg: Dict[str, Any]) -> float:
    boosts = _load_dynamic_boosts(cfg)

    if meta.get("size_tag") == "70":
        score += boosts.get("checkpoint_prior", 0.0)
    if meta.get("has_scripture_anchor"):
        score += boosts.get("scripture_anchor", 0.0)
    if meta.get("has_inheritance_edge"):
        score += boosts.get("inheritance_edge", 0.0)
    if meta.get("scar_context"):
        score += boosts.get("scar_context", 0.0)

    q = meta.get("query","") or ""
    doc_id = meta.get("doc_id","") or ""
    explicit_prayer = parse_prayer_num(q)
    if explicit_prayer is not None and doc_matches_expected_namespace(doc_id, explicit_prayer):
        score += boosts.get("namespace_match", 0.0)

    roles, role_loops = detect_roles_and_loops(q)
    explicit_loop = parse_loop_num(q)
    role_ok = roles_consistent_with_loops(role_loops, explicit_loop) and \
              loop_consistent_with_prayer(explicit_loop, explicit_prayer)
    if roles and role_ok:
        score += boosts.get("roles_61_72", 0.0)

    score += _context_match_bonus(meta)

    if meta.get("meta_reason") == "dense_top":
        score += boosts.get("dense_bonus", 0.10)

    return score
