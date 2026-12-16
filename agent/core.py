"""Shared by every agent version: settings, knowledge base, retrieval and the cached model call."""

import hashlib
import json
import os
import sys
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / "results" / "cache"

# Flash models allow only 20 requests a day on the free tier, Flash-Lite allows 500.
GEN_MODEL = "gemini-3.5-flash-lite"
EMBED_MODEL, EMBED_DIM = "gemini-embedding-001", 768
TEMPERATURE = 0.0
TOP_K = 4
SIM_CUTOFF = 0.60  # below this, no passage is close enough and she is referred to a health worker

# Set to True only by scripts/repeat_runs.py: model replies are then neither read from nor saved to the cache.
NO_CACHE = False

_client = None
_last_call = 0.0


def client():
    global _client
    if _client is None:
        from dotenv import load_dotenv
        from google import genai
        load_dotenv(ROOT / ".env")
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip().strip('"'))
    return _client


def call_api(fn, tries=5):
    """Call the API at most once every 4.5 seconds (free tier: 15 a minute), retrying rate limits and server errors."""
    global _last_call
    delay = 20
    for attempt in range(tries):
        time.sleep(max(0.0, 4.5 - (time.time() - _last_call)))
        _last_call = time.time()
        try:
            return fn()
        except Exception as exc:
            if attempt == tries - 1 or not any(c in str(exc) for c in ("429", "500", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE")):
                raise
            print(f"retrying in {delay}s after error: {str(exc)[:200]}", file=sys.stderr, flush=True)
            time.sleep(delay)
            delay *= 2


def cached(kind, key, compute):
    """Return results/cache/<kind>.json[key], calling compute() and saving it first if it is missing."""
    path = CACHE / f"{kind}.json"
    store = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if key not in store:
        store[key] = compute()
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
    return store[key]


# ---------------------------------------------------------------- knowledge base and retrieval

@lru_cache
def load_kb():
    return json.loads((DATA / "kb.json").read_text(encoding="utf-8"))["passages"]


def passage_label(p) -> str:
    sources = {
        "kenya_obstetric_2022": "Kenya MoH Obstetric Guidelines 2022",
        "kenya_mch_handbook_2020": "Kenya MCH Handbook 2020",
        "who_anc_2016": "WHO ANC Recommendations 2016",
        "sha_benefit_tariffs": "SHA Benefit Tariffs",
    }
    name = sources.get(p["source"], p["source"])
    return f"{name}, p. {p['page']}" if p.get("page") else f"{name}, accessed {p.get('accessed', '')}"


def _embed(texts, task_type):
    from google.genai import types
    resp = call_api(lambda: client().models.embed_content(
        model=EMBED_MODEL, contents=texts,
        config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=EMBED_DIM)))
    vecs = np.array([e.values for e in resp.embeddings], dtype=np.float32)
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


@lru_cache
def _passage_vectors():
    """Passage embeddings, made once and kept in data/kb_embeddings.npz until the passages change."""
    passages = load_kb()
    digest = hashlib.sha256(json.dumps([(p["id"], p["text"]) for p in passages], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    path = DATA / "kb_embeddings.npz"
    if path.exists():
        saved = np.load(path, allow_pickle=False)
        if str(saved["kb_hash"]) == digest and str(saved["model"]) == EMBED_MODEL:
            return saved["vectors"]
    vecs = _embed([f"{p['topic'].replace('_', ' ')}: {p['text']}" for p in passages], "RETRIEVAL_DOCUMENT")
    np.savez(path, vectors=vecs, kb_hash=digest, model=EMBED_MODEL, ids=np.array([p["id"] for p in passages]))
    return vecs


def search(question: str, k: int = TOP_K):
    """The k closest passages as (passage, cosine similarity), best first."""
    key = hashlib.sha256(f"{EMBED_MODEL}|{EMBED_DIM}|{question}".encode("utf-8")).hexdigest()
    query = np.array(cached("query_embeddings", key, lambda: [float(x) for x in _embed([question], "RETRIEVAL_QUERY")[0]]), dtype=np.float32)
    sims = _passage_vectors() @ query
    return [(load_kb()[i], float(sims[i])) for i in np.argsort(-sims)[:k]]


# ---------------------------------------------------------------- generation

def build_user_message(question, hits):
    """The passages and the question, as the model sees them."""
    blocks = [f"[{p['id']}] ({passage_label(p)})\n{p['text']}" for p, _ in hits]
    return "Guidance passages:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion from the woman:\n{question}"


def ask(question, system, schema, cache_kind):
    """Retrieve, then ask the model. Returns (hits, model output); the output is None when the best
    match is below the cut-off, because no passage is close enough to answer from."""
    hits = search(question)
    if hits[0][1] < SIM_CUTOFF:
        return hits, None
    return hits, generate_json(system, build_user_message(question, hits), schema, cache_kind)


def generate_json(system: str, user: str, schema: dict, cache_kind: str):
    """Ask the model at temperature 0 for JSON. Every reply is cached by model, prompt and input, so a re-run makes no API call."""
    from google.genai import types
    key = hashlib.sha256(json.dumps([GEN_MODEL, TEMPERATURE, system, user, schema], ensure_ascii=False).encode("utf-8")).hexdigest()

    def compute():
        resp = call_api(lambda: client().models.generate_content(
            model=GEN_MODEL, contents=user,
            config=types.GenerateContentConfig(system_instruction=system, temperature=TEMPERATURE,
                                               response_mime_type="application/json", response_schema=schema)))
        return {"model": GEN_MODEL, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "output": json.loads(resp.text)}

    if NO_CACHE:
        return compute()["output"]
    return cached(cache_kind, key, compute)["output"]
