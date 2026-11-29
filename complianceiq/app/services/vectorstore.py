"""
Qdrant-backed vector store with:
  - Hybrid search (dense vector + BM25 keyword) via two Qdrant queries fused with RRF
  - MMR diversity/deduplication on the fused candidate set
  - Adaptive top-k (score-gap cutoff instead of a fixed number)
  - Parent-child metadata so small "child" chunks can expand to larger "parent" context
"""
import logging
import os
import threading
import uuid
from collections import defaultdict

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from rank_bm25 import BM25Okapi

logger = logging.getLogger("vectorstore")
COLLECTION = os.getenv("QDRANT_COLLECTION", "complianceiq_docs")
EMBED_DIM = int(os.getenv("EMBED_DIM", "3072"))  # gemini-embedding-001 default dim


def _env(name: str) -> str:
    # tolerate stray spaces/quotes pasted into hosting dashboards
    return (os.getenv(name) or "").strip().strip('"').strip("'").strip()


def _client() -> QdrantClient:
    url = _env("QDRANT_URL")
    api_key = _env("QDRANT_API_KEY") or None
    if url:
        logger.info(f"Qdrant: using cloud cluster at {url.split('//')[-1].split('.')[0][:8]}...")
        return QdrantClient(url=url, api_key=api_key, timeout=30)
    if os.getenv("RENDER") or os.getenv("RAILWAY_ENVIRONMENT"):
        logger.error("QDRANT_URL is not set on this host - using a local store that is WIPED on every restart. "
                     "Set QDRANT_URL and QDRANT_API_KEY in the service's environment variables.")
    # local fallback (on-disk) so the app still runs without a Qdrant Cloud cluster
    path = os.path.join(os.getcwd(), "data", "qdrant_local")
    os.makedirs(path, exist_ok=True)
    return QdrantClient(path=path)


_qdrant = _client()


def _ensure_collection():
    existing = [c.name for c in _qdrant.get_collections().collections]
    if COLLECTION not in existing:
        _qdrant.create_collection(
            collection_name=COLLECTION,
            vectors_config=qmodels.VectorParams(size=EMBED_DIM, distance=qmodels.Distance.COSINE),
        )
    # Qdrant Cloud requires payload indexes on fields used in filters
    if _env("QDRANT_URL"):
        for field in ("doc_type", "department", "doc_name"):
            try:
                _qdrant.create_payload_index(
                    collection_name=COLLECTION,
                    field_name=field,
                    field_schema=qmodels.PayloadSchemaType.KEYWORD,
                )
            except Exception as e:
                logger.info(f"payload index '{field}' not created (may already exist): {e}")


_ensure_collection()


def store_chunks(chunks: list[dict], embeddings: list[list[float]]):
    """Store child chunks (with parent_text in metadata) and their embeddings."""
    points = []
    for chunk, vec in zip(chunks, embeddings):
        payload = dict(chunk["metadata"])
        payload["text"] = chunk["text"]
        payload["parent_text"] = chunk.get("parent_text", chunk["text"])
        points.append(
            qmodels.PointStruct(id=str(uuid.uuid4()), vector=vec, payload=payload)
        )
    _qdrant.upsert(collection_name=COLLECTION, points=points)
    invalidate_bm25_cache()


# BM25 index cache: building it means downloading every chunk from Qdrant, so we
# build once per (doc_type, department) and rebuild only after new uploads.
_bm25_cache: dict = {}
_bm25_lock = threading.Lock()


def invalidate_bm25_cache():
    with _bm25_lock:
        _bm25_cache.clear()


def _get_bm25(doc_type, department):
    key = (doc_type, department)
    with _bm25_lock:
        cached = _bm25_cache.get(key)
    if cached is not None:
        return cached
    corpus = _scroll_all(doc_type=doc_type, department=department)
    bm25 = BM25Okapi([c["text"].lower().split() for c in corpus]) if corpus else None
    with _bm25_lock:
        _bm25_cache[key] = (corpus, bm25)
    return corpus, bm25


def _build_filter(doc_type: str | None = None, department: str | None = None) -> qmodels.Filter | None:
    """Server-side filter - department is a hard access boundary, not just a UI hint."""
    conditions = []
    if doc_type:
        conditions.append(qmodels.FieldCondition(key="doc_type", match=qmodels.MatchValue(value=doc_type)))
    if department:
        conditions.append(qmodels.FieldCondition(key="department", match=qmodels.MatchValue(value=department)))
    return qmodels.Filter(must=conditions) if conditions else None


def _scroll_all(doc_type: str | None = None, department: str | None = None, limit: int = 5000) -> list[dict]:
    flt = _build_filter(doc_type, department)
    records, _ = _qdrant.scroll(collection_name=COLLECTION, scroll_filter=flt, limit=limit, with_payload=True)
    return [{"id": r.id, "text": r.payload.get("text", ""), "metadata": r.payload} for r in records]


def _bm25_search(query: str, doc_type: str | None, top_k: int, department: str | None = None) -> list[dict]:
    corpus, bm25 = _get_bm25(doc_type, department)
    if not corpus:
        return []
    scores = bm25.get_scores(query.lower().split())
    ranked = sorted(zip(corpus, scores), key=lambda x: x[1], reverse=True)[:top_k]
    return [{**c, "score": s} for c, s in ranked if s > 0]


def _dense_search(
    query_embedding: list[float],
    doc_type: str | None,
    top_k: int,
    department: str | None = None,
) -> list[dict]:

    flt = _build_filter(doc_type, department)

    response = _qdrant.query_points(
        collection_name=COLLECTION,
        query=query_embedding,
        query_filter=flt,
        limit=top_k,
        with_payload=True,
    )

    hits = response.points

    return [
        {
            "id": h.id,
            "text": h.payload.get("text", ""),
            "metadata": h.payload,
            "score": h.score,
        }
        for h in hits
    ]

def _rrf_fuse(rank_lists: list[list[dict]], k: int = 60) -> list[dict]:
    """Reciprocal Rank Fusion across multiple ranked lists, keyed by chunk id."""
    scores = defaultdict(float)
    items = {}
    for rank_list in rank_lists:
        for rank, item in enumerate(rank_list):
            key = item.get("id") or item["text"][:80]
            scores[key] += 1.0 / (k + rank + 1)
            items[key] = item
    fused = sorted(items.values(), key=lambda it: scores[it.get("id") or it["text"][:80]], reverse=True)
    for it in fused:
        it["rrf_score"] = scores[it.get("id") or it["text"][:80]]
    return fused


def _mmr(candidates: list[dict], top_k: int, lambda_mult: float = 0.7) -> list[dict]:
    """Maximal Marginal Relevance dedup using token-overlap as a lightweight similarity proxy."""
    if not candidates:
        return []
    selected = [candidates[0]]
    remaining = candidates[1:]

    def overlap(a: str, b: str) -> float:
        sa, sb = set(a.lower().split()), set(b.lower().split())
        if not sa or not sb:
            return 0.0
        return len(sa & sb) / len(sa | sb)

    while remaining and len(selected) < top_k:
        best, best_score = None, -1e9
        for cand in remaining:
            max_sim = max(overlap(cand["text"], s["text"]) for s in selected)
            mmr_score = lambda_mult * (cand.get("rrf_score", cand.get("score", 0))) - (1 - lambda_mult) * max_sim
            if mmr_score > best_score:
                best, best_score = cand, mmr_score
        selected.append(best)
        remaining.remove(best)
    return selected


def _adaptive_cutoff(ranked: list[dict], min_k: int = 3, max_k: int = 12, gap_threshold: float = 0.35) -> list[dict]:
    """Keep candidates until there's a big relative drop-off in score, instead of a fixed n_results."""
    if len(ranked) <= min_k:
        return ranked
    keys = [it.get("rrf_score", it.get("score", 0)) for it in ranked]
    top = keys[0] or 1e-9
    cutoff = min(max_k, len(ranked))
    for i in range(min_k, min(max_k, len(ranked))):
        drop = (keys[i - 1] - keys[i]) / (top if top else 1)
        if drop > gap_threshold:
            cutoff = i
            break
    return ranked[:cutoff]


def retrieve_relevant_chunks(
    query_embedding: list[float],
    n_results: int = 5,
    doc_type: str | None = None,
    query_text: str | None = None,
    department: str | None = None,
    use_hybrid: bool = True,
    use_mmr: bool = True,
    use_adaptive: bool = True,
    expand_to_parent: bool = True,
) -> list[dict]:
    """Production retrieval pipeline: hybrid search -> RRF -> MMR -> adaptive cutoff -> parent expansion.
    `department`, when set, is enforced as a server-side filter - the real RBAC boundary,
    not just a UI-level hint."""
    candidate_pool = max(n_results * 4, 20)

    dense_hits = _dense_search(query_embedding, doc_type, candidate_pool, department=department)
    if use_hybrid and query_text:
        bm25_hits = _bm25_search(query_text, doc_type, candidate_pool, department=department)
        fused = _rrf_fuse([dense_hits, bm25_hits])
    else:
        fused = dense_hits
        for it in fused:
            it["rrf_score"] = it.get("score", 0)

    if use_mmr:
        fused = _mmr(fused, top_k=candidate_pool)

    final = _adaptive_cutoff(fused, min_k=min(3, n_results), max_k=max(n_results, 8)) if use_adaptive else fused[:n_results]

    chunks = []
    seen = set()

    for it in final:
        meta = dict(it["metadata"])

    # unique parent/document
        key = (
        meta.get("doc_name"),
        meta.get("doc_type"),
        meta.get("parent_id", meta.get("chunk_index"))
    )

        if key in seen:
            continue

        seen.add(key)

        text = (
        meta.get("parent_text", it["text"])
        if expand_to_parent
        else it["text"]
    )

        chunks.append({
        "text": text,
        "metadata": meta,
        "score": it.get("rrf_score", it.get("score", 0))
    })

    return chunks


def get_all_chunks_for_doc(doc_name: str) -> list[dict]:
    flt = qmodels.Filter(must=[qmodels.FieldCondition(key="doc_name", match=qmodels.MatchValue(value=doc_name))])
    try:
        records, _ = _qdrant.scroll(collection_name=COLLECTION, scroll_filter=flt, limit=5000, with_payload=True)
        return [{"text": r.payload.get("text", ""), "metadata": r.payload} for r in records]
    except Exception as e:
        logger.error(f"Qdrant scroll for doc '{doc_name}' failed: {e}")
        return []


def index_status() -> dict:
    """Diagnostics: what this backend actually sees in Qdrant (no secrets)."""
    out = {
        "mode": "cloud" if _env("QDRANT_URL") else "local-disk",
        "collection": COLLECTION,
        "expected_dim": EMBED_DIM,
    }
    try:
        info = _qdrant.get_collection(COLLECTION)
        out["points"] = info.points_count
        vec = info.config.params.vectors
        out["collection_dim"] = getattr(vec, "size", str(vec))
        out["payload_indexes"] = sorted((info.payload_schema or {}).keys())
    except Exception as e:
        out["collection_error"] = str(e)
    try:
        records, _ = _qdrant.scroll(collection_name=COLLECTION, limit=200, with_payload=True)
        out["sample_docs"] = sorted({(r.payload.get("doc_name"), r.payload.get("doc_type"), r.payload.get("department")) for r in records}, key=str)
    except Exception as e:
        out["scroll_error"] = str(e)
    try:
        flt = qmodels.Filter(must=[qmodels.FieldCondition(key="doc_name", match=qmodels.MatchValue(value="__probe__"))])
        _qdrant.scroll(collection_name=COLLECTION, scroll_filter=flt, limit=1)
        out["filtered_scroll"] = "ok"
    except Exception as e:
        out["filtered_scroll_error"] = str(e)
    return out




def list_indexed_documents():
    """
    Returns all indexed documents with their name and type.
    """
    try:
        records, _ = _qdrant.scroll(
            collection_name=COLLECTION,
            limit=5000,
            with_payload=True,
        )

        docs = {}

        for r in records:
            payload = r.payload

            name = payload.get("doc_name")
            dtype = payload.get("doc_type")

            if name and name not in docs:
                docs[name] = {
                    "name": name,
                    "type": dtype,
                }

        return list(docs.values())

    except Exception:
        return []