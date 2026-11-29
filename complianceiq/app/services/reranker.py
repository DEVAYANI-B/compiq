"""Cross-encoder reranking, HyDE query rewriting, and a cheap faithfulness check."""
import os
from app.services.llm_router import generate_answer

_CROSS_ENCODER = None
# The cross-encoder needs PyTorch (~400 MB RAM, slow on small CPUs). Set
# RERANKER_ENABLED=false on small hosts (e.g. Render free tier) to skip it;
# hybrid search + RRF ordering is used instead.
RERANKER_ENABLED = os.getenv("RERANKER_ENABLED", "true").lower() == "true"


def _get_cross_encoder():
    global _CROSS_ENCODER
    if _CROSS_ENCODER is None:
        from sentence_transformers import CrossEncoder
        model_name = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
        _CROSS_ENCODER = CrossEncoder(model_name)
    return _CROSS_ENCODER


def warmup():
    """Load the cross-encoder ahead of time so the first user request isn't slow."""
    if not RERANKER_ENABLED:
        return
    try:
        _get_cross_encoder()
    except Exception:
        pass


def rerank(query: str, chunks: list[dict], top_k: int | None = None) -> list[dict]:
    """Rerank fused/deduped candidates with a cross-encoder. Falls back to
    original order if the reranker model can't be loaded (e.g. no internet)."""
    if not chunks:
        return chunks
    if not RERANKER_ENABLED:
        return chunks[:top_k] if top_k else chunks
    try:
        model = _get_cross_encoder()
        pairs = [(query, c["text"]) for c in chunks]
        scores = model.predict(pairs)
        ranked = [c for _, c in sorted(zip(scores, chunks), key=lambda x: x[0], reverse=True)]
    except Exception:
        ranked = chunks
    return ranked[:top_k] if top_k else ranked


def rewrite_query(query: str) -> str:
    """HyDE-style query rewriting: generate a hypothetical answer and use it to
    enrich the retrieval query, which helps a lot on vague/short questions.
    Costs one extra LLM call per search, so it is off unless QUERY_REWRITE=true."""
    if os.getenv("QUERY_REWRITE", "false").lower() != "true":
        return query
    if len(query.split()) > 12:
        return query  # already specific enough
    try:
        hypothetical = generate_answer(
            f"Write a short, plausible one-paragraph answer (even if you're not sure) "
            f"to this compliance/legal question, so it can be used purely to improve document "
            f"search relevance:\n\n{query}"
        )
        return f"{query}\n\n{hypothetical}"
    except Exception:
        return query


def faithfulness_check(answer: str, context: str) -> dict:
    """Cheap second LLM call that verifies the answer's claims are grounded in
    the retrieved context. Returns a dict so callers can surface it or log it."""
    prompt = f"""You are a strict fact-checker. Given the CONTEXT and an ANSWER that was
supposedly derived from it, respond with ONLY one word: "GROUNDED" if every factual claim in
the answer is supported by the context, or "UNGROUNDED" if the answer makes claims not present
in the context.

CONTEXT:
{context[:6000]}

ANSWER:
{answer}

VERDICT:"""
    try:
        verdict = generate_answer(prompt, total_timeout=20).strip().upper()
        grounded = "UNGROUNDED" not in verdict
        return {"grounded": grounded, "raw": verdict}
    except Exception as e:
        return {"grounded": None, "raw": f"faithfulness check failed: {e}"}
