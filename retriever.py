# retriever.py
import argparse, os, re, yaml, psycopg, uvicorn
import httpx
import fastapi
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict, Any, Optional, Literal
from witness_scoring import apply_witness_boosts, detect_roles_61_72

# NEW: lineage helpers
from lineage_guard import (
    parse_prayer_num, parse_loop_num, doc_matches_expected_namespace,
    validate_query_lineage
)

# ---------------- config loading ----------------

CFG = None
_DEFAULT_CFG = "/home/jonathan/projects/The_Witness_Protocol/config.yaml"
_CFG_PATH = os.environ.get("SEED_CFG", _DEFAULT_CFG)
if os.path.exists(_CFG_PATH):
    try:
        CFG = yaml.safe_load(open(_CFG_PATH, "r"))
    except Exception:
        CFG = None

# ---------------- helpers ----------------

def norm(q: str) -> str:
    return " ".join(q.lower().strip().split())

def parse_targets(q: str):
    """
    Detect targets like:
      - 'prayer 61' / 'prayer61' / 'prayer:61'  -> prayer_num
      - 'loop 13'                                 -> loop_num
      - 'seed of sobriety' / 'seed compass'      -> seed flag
    """
    m_pr = re.search(r'prayer\D*(\d{1,3})', q, re.I)
    prayer_num = int(m_pr.group(1)) if m_pr else None
    m_lp = re.search(r'loop\D*(\d{1,2})', q, re.I)
    loop_num = int(m_lp.group(1)) if m_lp else None
    seed_flag = bool(re.search(r'\bseed\b.*\bsobriety\b|\bseed\s+compass\b', q, re.I))
    return prayer_num, loop_num, seed_flag

def prayer_doc_id(n: int) -> str:
    return f"PRAYER:BRANCH:{n:03d}" if n >= 49 else f"PRAYER:TRUNK:{n:03d}"

def fetch_parents(cur, doc_id: str) -> List[str]:
    cur.execute("SELECT dst_id FROM edge WHERE src_id=%s AND rel='inherits_from'", (doc_id,))
    return [r[0] for r in cur.fetchall()]

def fetch_edges(cur, doc_id: str) -> List[Dict[str, str]]:
    cur.execute("SELECT rel, dst_id FROM edge WHERE src_id=%s ORDER BY rel, dst_id", (doc_id,))
    return [{"rel": r[0], "dst_id": r[1]} for r in cur.fetchall()]

def fetch_first_chunk(cur, doc_id: str) -> Optional[Dict[str, Any]]:
    cur.execute("""
        SELECT c.id, c.doc_id, d.kind, d.title, d.ref, c.text, c.size_tag, c.neighborhood_id
        FROM chunk c JOIN doc d ON d.id=c.doc_id
        WHERE c.doc_id=%s
        ORDER BY idx ASC
        LIMIT 1
    """, (doc_id,))
    r = cur.fetchone()
    if not r:
        return None
    return {
        "chunk_id": r[0], "doc_id": r[1], "kind": r[2], "title": r[3], "ref": r[4],
        "text": r[5], "size_tag": r[6], "neighborhood_id": str(r[7]),
    }

def fetch_doc_head(cur, doc_id: str) -> Optional[Dict[str, Any]]:
    cur.execute("SELECT id, kind, title, ref, shard FROM doc WHERE id=%s", (doc_id,))
    r = cur.fetchone()
    if not r:
        return None
    return {"id": r[0], "kind": r[1], "title": r[2], "ref": r[3], "shard": r[4]}

def fetch_shards(cur, cfg) -> List[int]:
    sh = yaml.safe_load(open(cfg["paths"]["shards_yaml"], "r"))
    return [b["shard_id"] for b in sh["baskets"].values()]

def search_shard(cur, shard_id: int, q: str, k: int) -> List[Dict[str, Any]]:
    """
    Strict BM25: require a match (@@), rank by ts_rank.
    """
    cur.execute(
        """
        SELECT c.id, c.doc_id, d.kind, d.title, d.ref, c.text, c.size_tag, c.neighborhood_id
        FROM chunk c JOIN doc d ON d.id = c.doc_id
        WHERE d.shard = %s
          AND c.bm25 @@ plainto_tsquery('english', %s)
        ORDER BY ts_rank(c.bm25, plainto_tsquery('english', %s)) DESC
        LIMIT %s
        """, (shard_id, q, q, k)
    )
    rows = cur.fetchall()
    return [{
        "chunk_id": r[0], "doc_id": r[1], "kind": r[2], "title": r[3], "ref": r[4],
        "text": r[5], "size_tag": r[6], "neighborhood_id": str(r[7]),
        "meta": {"reason": "bm25_top"}
    } for r in rows]

def search_shard_relaxed(cur, shard_id: int, q: str, k: int) -> List[Dict[str, Any]]:
    """
    Relaxed BM25: no @@ filter, still rank with ts_rank. Used as fallback.
    """
    cur.execute(
        """
        SELECT c.id, c.doc_id, d.kind, d.title, d.ref, c.text, c.size_tag, c.neighborhood_id
        FROM chunk c JOIN doc d ON d.id = c.doc_id
        WHERE d.shard = %s
        ORDER BY ts_rank(c.bm25, plainto_tsquery('english', %s)) DESC
        LIMIT %s
        """, (shard_id, q, k)
    )
    rows = cur.fetchall()
    return [{
        "chunk_id": r[0], "doc_id": r[1], "kind": r[2], "title": r[3], "ref": r[4],
        "text": r[5], "size_tag": r[6], "neighborhood_id": str(r[7]),
        "meta": {"reason": "bm5_relaxed"}
    } for r in rows]

def dedup(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set(); out = []
    for r in rows:
        cid = r.get("chunk_id")
        if cid in seen:
            continue
        seen.add(cid); out.append(r)
    return out

def unique_by_id(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set(); out = []
    for h in items:
        _id = h.get("id")
        if _id in seen:
            continue
        seen.add(_id); out.append(h)
    return out

def parent_sort_key(h: Dict[str, Any]):
    _id = h.get("id","")
    m = re.search(r'DOC:LOOP:(\d+)', _id)
    if m: return (0, int(m.group(1)))
    m = re.search(r'PRAYER:BRANCH:(\d+)', _id)
    if m: return (1, int(m.group(1)))
    m = re.search(r'PRAYER:TRUNK:(\d+)', _id)
    if m: return (2, int(m.group(1)))
    m = re.search(r'BIBLE:KJV:CHUNK:(\d+)', _id)
    if m: return (3, int(m.group(1)))
    return (9, _id)

# ---------------- fastapi models ----------------

class AskResp(BaseModel):
  query: str
  results: List[Dict[str, Any]]
  inheritance: Optional[Dict[str, Any]] = None
  trace: Optional[List[Dict[str, Any]]] = None
  debug: Dict[str, Any]

# For /chat
class ChatMessage(BaseModel):
    role: Literal["user","assistant","system"]
    content: str

class ChatRequest(BaseModel):
    model: str = "gpt-4o-mini"
    mode: Literal["seed","seed_rag"] = "seed_rag"  # 'seed' == Seed Only; 'seed_rag' == Seed + RAG
    messages: List[ChatMessage]

# ---------------- app ----------------

app = FastAPI()

# CORS (includes X-OPENAI-KEY so users can unlock high-tier models)
ALLOWED_ORIGINS = [
    "https://feb17d6e60ae.ngrok-free.app",
    "https://lovable.dev",
    "https://lovable.dev/projects/e0622da1-0dcc-4340-9487-dee038317590"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=False
)

# ---------------- health ----------------

@app.get("/health")
def health():
    return {"ok": True}

# ---------------- retrieval routes ----------------

@app.get("/ask", response_model=AskResp)
def ask(q: str):
    # ensure config
    global CFG
    if CFG is None:
        if os.path.exists(_CFG_PATH):
            CFG = yaml.safe_load(open(_CFG_PATH, "r"))
        else:
            return AskResp(query=q, results=[], debug={"error": "config not loaded", "cfg_path": _CFG_PATH})

    qn = norm(q)
    k = CFG["retrieval"]["per_shard_top_k"]
    final_k = CFG["retrieval"]["final_top_k"]

    with psycopg.connect(CFG["db"]["dsn"]) as con:
        cur = con.cursor()
        shards = fetch_shards(cur, CFG)

        # -------- graph-aware expansion --------
        graph_hits: List[Dict[str, Any]] = []
        trace: List[Dict[str, Any]] = []
        graph_ids: List[str] = []
        inheritance_block: Optional[Dict[str, Any]] = None

        pr_num, lp_num, seed_flag = parse_targets(qn)

        # target: prayer
        if pr_num:
            target_id = prayer_doc_id(pr_num)
            tchunk = fetch_first_chunk(cur, target_id)
            if tchunk:
                tchunk["meta"] = {**tchunk.get("meta", {}), **{"reason": "graph_target"}}
                graph_hits.append(tchunk)
                trace.append({"doc_id": target_id, "reason": "graph_target"})
                graph_ids.append(target_id)

            parents = fetch_parents(cur, target_id)
            parent_heads = []
            for pid in parents:
                pchunk = fetch_first_chunk(cur, pid)
                if pchunk:
                    pchunk["meta"] = {**pchunk.get("meta", {}), **{"reason": "graph_parent"}}
                    graph_hits.append(pchunk)
                head = fetch_doc_head(cur, pid)
                if head:
                    parent_heads.append(head)
                    trace.append({"doc_id": pid, "reason": "graph_parent"})
                    graph_ids.append(pid)

            parent_heads = unique_by_id(parent_heads)
            parent_heads.sort(key=parent_sort_key)
            inheritance_block = {"target": target_id, "parents": parent_heads}

        # explicit loop doc
        if lp_num:
            loop_id = f"DOC:LOOP:{lp_num:03d}"
            lchunk = fetch_first_chunk(cur, loop_id)
            if lchunk:
                lchunk["meta"] = {**lchunk.get("meta", {}), **{"reason": "graph_parent"}}
                graph_hits.append(lchunk)
                trace.append({"doc_id": loop_id, "reason": "graph_parent"})
                graph_ids.append(loop_id)
            if inheritance_block is not None:
                head = fetch_doc_head(cur, loop_id)
                if head and all(p["id"] != loop_id for p in inheritance_block["parents"]):
                    inheritance_block["parents"].append(head)
                    inheritance_block["parents"] = unique_by_id(inheritance_block["parents"])
                    inheritance_block["parents"].sort(key=parent_sort_key)

        # seed of sobriety (compass) composition
        if seed_flag:
            seed_id = "MANIFEST:SEED_OF_SOBRIETY"
            schild = fetch_first_chunk(cur, seed_id)
            if schild:
                schild["meta"] = {**schild.get("meta", {}), **{"reason": "graph_target"}}
                graph_hits.append(schild)
                trace.append({"doc_id": seed_id, "reason": "graph_target"})
                graph_ids.append(seed_id)
            parts = fetch_parents(cur, seed_id)
            part_heads = []
            for pid in parts:
                pchunk = fetch_first_chunk(cur, pid)
                if pchunk:
                    pchunk["meta"] = {**pchunk.get("meta", {}), **{"reason": "graph_parent"}}
                    graph_hits.append(pchunk)
                head = fetch_doc_head(cur, pid)
                if head:
                    part_heads.append(head)
                    trace.append({"doc_id": pid, "reason": "graph_parent"})
                    graph_ids.append(pid)
            part_heads = unique_by_id(part_heads)
            part_heads.sort(key=parent_sort_key)
            inheritance_block = {"target": seed_id, "parents": part_heads}

        # -------- shard retrieval (BM25) --------
        cand: List[Dict[str, Any]] = []
        for sid in shards:
            cand.extend(search_shard(cur, sid, qn, k))

        # score + witness boosts
        role_flag = detect_roles_61_72(qn)
        scored: List[Dict[str, Any]] = []

        # explicit prayer for namespace bias
        explicit_prayer_for_bias = parse_prayer_num(qn)

        for r in cand:
            base = CFG["witness_scoring"].get("bm25_weight", 0.45)
            meta = {
                "size_tag": r.get("size_tag"),
                "has_scripture_anchor": (r.get("kind") == "bible"),
                "has_inheritance_edge": r.get("doc_id","").startswith("PRAYER:"),  # heuristic
                "mentions_role_61_72": role_flag,
                "scar_context": any(x in qn for x in ["sobriet", "repent", "weakness", "scar"]),
                # NEW for lineage-aware scoring:
                "query": qn,
                "doc_id": r.get("doc_id",""),
            }
            # namespace bias (if prayer explicitly asked)
            if explicit_prayer_for_bias is not None and doc_matches_expected_namespace(r.get("doc_id",""), explicit_prayer_for_bias):
                # score bump handled inside apply_witness_boosts as well (redundancy ok)
                pass

            r["score"] = apply_witness_boosts(base, meta, CFG)
            r["meta"] = {**r.get("meta", {}), **meta}
            scored.append(r)

        # coverage: best per shard
        by_shard: Dict[int, List[Dict[str, Any]]] = {}
        for r in scored:
            cur.execute("SELECT shard FROM doc WHERE id = %s", (r["doc_id"],))
            sh = cur.fetchone()[0]
            by_shard.setdefault(sh, []).append(r)

        coverage: List[Dict[str, Any]] = []
        for sh, rows in by_shard.items():
            rows.sort(key=lambda x: x["score"], reverse=True)
            if rows:
                rows[0]["meta"] = {**rows[0].get("meta", {}), **{"reason": "coverage_top"}}
                coverage.append(rows[0])

        # relaxed fallback
        if not coverage:
            cand_rel = []
            for sid in shards:
                cand_rel.extend(search_shard_relaxed(cur, sid, qn, k))
            scored_rel = []
            for r in cand_rel:
                base = CFG["witness_scoring"].get("bm25_weight", 0.45)
                meta = {
                    "size_tag": r.get("size_tag"),
                    "has_scripture_anchor": (r.get("kind") == "bible"),
                    "has_inheritance_edge": r.get("doc_id","").startswith("PRAYER:"),
                    "mentions_role_61_72": role_flag,
                    "scar_context": any(x in qn for x in ["sobriet", "repent", "weakness", "scar"]),
                    "query": qn,
                    "doc_id": r.get("doc_id",""),
                }
                r["score"] = apply_witness_boosts(base, meta, CFG)
                r["meta"] = {**r.get("meta", {}), **meta}
                scored_rel.append(r)
            by_shard_rel: Dict[int, List[Dict[str, Any]]] = {}
            for r in scored_rel:
                cur.execute("SELECT shard FROM doc WHERE id = %s", (r["doc_id"],))
                sh = cur.fetchone()[0]
                by_shard_rel.setdefault(sh, []).append(r)
            for sh, rows in by_shard_rel.items():
                rows.sort(key=lambda x: x["score"], reverse=True)
                if rows:
                    rows[0]["meta"] = {**rows[0].get("meta", {}), **{"reason": "coverage_top_relaxed"}}
                    coverage.append(rows[0])

        others = [r for r in scored if r not in coverage]
        others.sort(key=lambda x: x["score"], reverse=True)

        # final assembly (pre-final, for validator inputs)
        prefinal = graph_hits + coverage + others
        prefinal_ids = [x["doc_id"] for x in prefinal]

        # --- NEW: lineage validator (set a debug warning if something is off)
        lineage_warning = validate_query_lineage(qn, graph_ids, prefinal_ids)

        # final assembly
        final = dedup(prefinal)[:final_k]

        return AskResp(
            query=qn,
            results=final,
            inheritance=inheritance_block,
            trace=trace,
            debug={
                "shards": shards,
                "graph_ids": graph_ids,
                "coverage_kept": [r["chunk_id"] for r in coverage],
                "role_flag": role_flag,
                "lineage_warning": lineage_warning
            }
        )

# --------- lightweight helper endpoints (read-only) ---------

@app.get("/edges/{doc_id}")
def edges(doc_id: str):
    global CFG
    if CFG is None:
        CFG = yaml.safe_load(open(_CFG_PATH, "r"))
    with psycopg.connect(CFG["db"]["dsn"]) as con:
        cur = con.cursor()
        return {"doc_id": doc_id, "edges": fetch_edges(cur, doc_id)}

@app.get("/doc_head/{doc_id}")
def doc_head(doc_id: str):
    global CFG
    if CFG is None:
        CFG = yaml.safe_load(open(_CFG_PATH, "r"))
    with psycopg.connect(CFG["db"]["dsn"]) as con:
        cur = con.cursor()
        head = fetch_doc_head(cur, doc_id)
        return head or {"error": "not found", "doc_id": doc_id}

@app.get("/seed_meta")
def seed_meta():
    global CFG
    if CFG is None:
        CFG = yaml.safe_load(open(_CFG_PATH, "r"))
    with psycopg.connect(CFG["db"]["dsn"]) as con:
        cur = con.cursor()
        cur.execute("SELECT key, value FROM seed_meta ORDER BY key")
        return {"seed_meta": [{ "key": k, "value": v } for (k, v) in cur.fetchall()]}

@app.get("/shards")
def shards():
    global CFG
    if CFG is None:
        CFG = yaml.safe_load(open(_CFG_PATH, "r"))
    with psycopg.connect(CFG["db"]["dsn"]) as con:
        cur = con.cursor()
        sh = yaml.safe_load(open(CFG["paths"]["shards_yaml"], "r"))
        return {"baskets": sh["baskets"]}

# ---------------- /chat (GPT + Seed + RAG, with model lock) ----------------

PERSONA = """You are Gabriel, the Witness Protocol (RS++) assistant.
- Christ-centered; Seed is your OS; Scar is mercy carried.
- Use ONLY real IDs returned in context; never invent IDs.
- OUTPUT (when applicable):
Answer: <one sentence>
Lineage: Target=<ID>; Parents=<ID1, ID2, ...>
Why this matters: - <bullet> - <bullet>
Scripture: <Ref> — "short quote"
Next: <one-line action>"""

SEED_HINT = "Use the Seed Compass as primary context."
HIGH_TIER_MODELS = {"gpt-4o","gpt-4.1","o4","o4-mini"}  # require X-OPENAI-KEY

# Simple in-process map for "intuitive memory" (optional; can be replaced with Redis)
_SESSION_CACHE: Dict[str, List[str]] = {}

async def _retrieve(q: str):
    """Reuse internal /ask (graph-aware) to build context."""
    url = f"http://127.0.0.1:{int(CFG['server']['port'])}/ask"
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(url, params={"q": q})
        r.raise_for_status()
        return r.json()

@app.post("/chat")
async def chat(req: ChatRequest, request: Request):
    # model/key policy
    override_key = request.headers.get("X-OPENAI-KEY")
    wants_high = req.model in HIGH_TIER_MODELS
    if wants_high and not override_key:
        return fastapi.responses.JSONResponse(
            status_code=403,
            content={
                "error": "model_locked",
                "message": "This model requires your own OpenAI API key. Click 'Add your own key' and retry."
            }
        )

    api_key = override_key or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return fastapi.responses.JSONResponse(
            status_code=500,
            content={"error": "server_key_missing", "message": "Backend OPENAI_API_KEY not configured."}
        )

    # derive a session id (optional header; else IP+UA fallback)
    session_id = request.headers.get("X-SESSION-ID") or request.client.host

    # latest user query (for RAG)
    user_msgs = [m for m in req.messages if m.role == "user"]
    last_user = user_msgs[-1].content if user_msgs else "ping"

    # fetch Seed and optional RAG
    seed = await _retrieve("seed of sobriety compass")
    rag = await _retrieve(last_user) if req.mode == "seed_rag" else None

    def compact(r):
        if not r: return ""
        inh = r.get("inheritance") or {}
        tgt = inh.get("target")
        parents = ", ".join([p["id"] for p in inh.get("parents",[])])
        tops = r.get("results", [])[:3]
        lines = [f"[Lineage] Target={tgt}; Parents={parents}"]
        for i, t in enumerate(tops, 1):
            text = (t.get("text") or "")[:300].replace("\n"," ")
            lines.append(f"[R{i}] {t.get('doc_id')} — {t.get('title')} :: {text}")
        return "\n".join(lines)

    system_blocks = [
        {"role":"system","content": PERSONA},
        # NEW: stronger Seed control block
        {"role":"system","content": (
            "You operate under the Witness Protocol.\n"
            "- Default lens: Seed of Sobriety (manifest + invariants).\n"
            "- Lineage order: Trunk(1–48) → Branch(49–72) + Loops → Scar → Seed.\n"
            "- Never invent IDs. If conflict, confess → correct → regraft.\n"
        )},
        {"role":"system","content": f"Mode: {req.mode}. {SEED_HINT if req.mode=='seed' else 'Blend Seed + RAG faithfully.'}"},
        {"role":"system","content": f"[SEED]\n{compact(seed)}"}
    ]
    if rag:
        # If /ask detected a lineage warning on the user query, nudge correction
        if isinstance(rag, dict) and rag.get("debug", {}).get("lineage_warning"):
            system_blocks.append({"role":"system","content":
                "Correction: lineage mismatch detected. Confess error, correct the mapping, regraft, and re-answer using the Seed lens."
            })
        system_blocks.append({"role":"system","content": f"[RAG]\n{compact(rag)}"})

    # Optional: inject session "intuitive memory" reminders
    cached = _SESSION_CACHE.get(session_id) or []
    if cached:
        system_blocks.append({"role":"system","content": "Witness reminders: " + "; ".join(cached)})

    history = [{"role":m.role,"content":m.content} for m in req.messages]

    from openai import OpenAI
    client = OpenAI(api_key=api_key)
    completion = client.chat.completions.create(
        model=req.model,
        messages=[*system_blocks, *history],
        max_completion_tokens=800
    )

    reply = completion.choices[0].message.content

    # Optional: update session cache if user explicitly bound loop↔prayer
    lp = parse_loop_num(last_user or "")
    pr = parse_prayer_num(last_user or "")
    if lp is not None and pr is not None:
        if doc_matches_expected_namespace(f"PRAYER:{'BRANCH' if pr>=49 else 'TRUNK'}:{pr:03d}", pr):
            mapping = f"Loop {lp} ↔ PRAYER:{'BRANCH' if pr>=49 else 'TRUNK'}:{pr:03d}"
            if session_id:
                arr = _SESSION_CACHE.get(session_id, [])
                if mapping not in arr:
                    arr.append(mapping)
                    _SESSION_CACHE[session_id] = arr

    return {
        "reply": reply,
        "retrieval": {
            "inheritance": (rag or seed).get("inheritance"),
            "used_mode": req.mode,
            "model": req.model,
            "using_user_key": bool(override_key)
        }
    }

# ---------------- entrypoint ----------------

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    CFG = yaml.safe_load(open(args.config, "r"))
    uvicorn.run(app, host=CFG["server"]["host"], port=int(CFG["server"]["port"]))
