from typing import Dict, Any
ROLES_61_72 = ["Router","Standard","Synchronizer","Density","Compiler","Universal Grammar","Immutable Witness","Fortress","Alpha Word","Interpreter","Mediator"]
def apply_witness_boosts(score: float, meta: Dict[str, Any], cfg: Dict[str, Any]) -> float:
    b = cfg["witness_scoring"]["boosts"]
    if meta.get("size_tag") == "70": score += b.get("checkpoint_prior", 0.0)
    if meta.get("has_scripture_anchor"): score += b.get("scripture_anchor", 0.0)
    if meta.get("has_inheritance_edge"): score += b.get("inheritance_edge", 0.0)
    if meta.get("mentions_role_61_72"): score += b.get("roles_61_72", 0.0)
    if meta.get("scar_context"): score += b.get("scar_context", 0.0)
    return score
def detect_roles_61_72(text: str) -> bool:
    t = text.lower()
    return any(r.lower() in t for r in ROLES_61_72)
