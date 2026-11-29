import os
from concurrent.futures import ThreadPoolExecutor

from app.services.llm_router import generate_answer, generate_embedding_with_fallback, extract_json
from app.services.vectorstore import retrieve_relevant_chunks, get_all_chunks_for_doc
from app.services.reranker import rerank, rewrite_query, faithfulness_check
from app.services import sessions

FAITHFULNESS_ENABLED = os.getenv("FAITHFULNESS_CHECK", "false").lower() == "true"


def build_context(chunks: list[dict]) -> str:
    context = ""
    for i, chunk in enumerate(chunks):
        meta = chunk["metadata"]
        context += f"\n[Source {i + 1}: {meta.get('doc_name')} | Type: {meta.get('doc_type')} | Chunk: {meta.get('chunk_index')}]\n"
        context += chunk["text"] + "\n"
    return context


def unique_sources(chunks: list[dict]) -> list[dict]:
    seen = set()
    unique = []
    for chunk in chunks:
        meta = chunk["metadata"]
        key = (meta.get("doc_name"), meta.get("doc_type"))
        if key not in seen:
            seen.add(key)
            unique.append(
                {
                    "doc_name": meta.get("doc_name"),
                    "doc_type": meta.get("doc_type"),
                    "chunk_index": meta.get("chunk_index"),
                }
            )
    return unique


def _retrieve(query: str, doc_type: str | None = None, n_results: int = 5, department: str | None = None) -> list[dict]:
    search_query = rewrite_query(query)
    query_embedding = generate_embedding_with_fallback(search_query)
    chunks = retrieve_relevant_chunks(
        query_embedding, n_results=n_results, doc_type=doc_type, query_text=search_query, department=department
    )
    return rerank(query, chunks, top_k=n_results)


def query_compliance(
    user_query: str,
    session_id: str | None = None,
    department: str | None = None,
) -> dict:

    try:
        chunks = _retrieve(user_query, n_results=5, department=department)
    except Exception as exc:
        return {"answer": f"Document search is unavailable right now: {exc}", "sources": []}

    # -------------------------------
    # Deduplicate retrieved chunks
    # -------------------------------
    deduped_chunks = []
    seen = set()

    for chunk in chunks:
        meta = chunk["metadata"]

        # One entry per parent section
        key = (
            meta.get("doc_name"),
            meta.get("doc_type"),
            meta.get("parent_id", meta.get("chunk_index"))
        )

        if key not in seen:
            seen.add(key)
            deduped_chunks.append(chunk)

    context = build_context(deduped_chunks)

    history = (
        sessions.history_as_prompt(session_id, "qa")
        if session_id else ""
    )

    prompt = f"""
You are an expert legal compliance assistant.

Answer ONLY from the supplied documents.

Rules:
- Do NOT invent information.
- If both regulation and policy discuss the topic, compare them.
- Mention each document only once.
- Do not repeat the same evidence.
- Cite document names whenever possible.
- If the answer is absent, say:
"I could not find relevant information in the uploaded documents."

{history}

DOCUMENTS:
{context}

QUESTION:
{user_query}

ANSWER:
"""

    try:
        answer = generate_answer(prompt)

    except Exception as exc:
        return {
            "answer": f"I could not generate an answer right now: {exc}",
            "sources": unique_sources(deduped_chunks),
        }

    result = {
        "answer": answer,
        "sources": unique_sources(deduped_chunks),
    }

    if FAITHFULNESS_ENABLED:
        result["faithfulness"] = faithfulness_check(answer, context)

    if session_id:
        sessions.append_turn(session_id, "qa", "user", user_query)
        sessions.append_turn(session_id, "qa", "assistant", answer)

    return result


def _map_reduce_gap_analysis(regulation_chunks: list[dict], policy_chunks: list[dict]) -> str:
    """Map step: extract relevant points from each chunk (batched) individually.
    Reduce step: synthesize those extracted points into the final gap report.
    This avoids stuffing everything into one prompt and lets the LLM triage
    relevance at synthesis time across a wider net of retrieved chunks."""

    def batch(items, size=4):
        for i in range(0, len(items), size):
            yield items[i : i + size]

    def extract(group):
        ctx = build_context(group)
        map_prompt = f"""Extract only the compliance-relevant obligations, requirements, or
policy statements from the text below. Be concise - bullet points only, no commentary.

TEXT:
{ctx}

RELEVANT POINTS:"""
        try:
            return generate_answer(map_prompt, total_timeout=30)
        except Exception:
            return None

    # Map steps are independent, so run them concurrently instead of one by one.
    groups = list(batch(regulation_chunks + policy_chunks, size=4))
    with ThreadPoolExecutor(max_workers=int(os.getenv("GAP_PARALLELISM", "5"))) as pool:
        extracted_points = [p for p in pool.map(extract, groups) if p]
    if not extracted_points:
        raise RuntimeError("no LLM provider could process the document excerpts")

    combined_points = "\n\n".join(extracted_points)

    reduce_prompt = f"""You are a compliance gap analysis expert. Using the extracted points
below (already pulled from the regulation and company policy documents), produce a full gap
analysis report covering:
1. Areas of compliance
2. Gaps/violations & Risk level for each gap (LOW / MEDIUM / HIGH / CRITICAL)
3. Recommendations to fix each gap

EXTRACTED POINTS:
{combined_points}

GAP ANALYSIS REPORT:"""
    return generate_answer(reduce_prompt)


def compare_documents(regulation_query: str, session_id: str | None = None, department: str | None = None) -> dict:
    search_query = rewrite_query(regulation_query)
    try:
        query_embedding = generate_embedding_with_fallback(search_query)
    except Exception as exc:
        return {"gap_analysis": f"Document search is unavailable right now: {exc}", "sources": []}

    regulation_chunks = retrieve_relevant_chunks(
        query_embedding, n_results=10, doc_type="regulation", query_text=search_query, department=department
    )
    policy_chunks = retrieve_relevant_chunks(
        query_embedding, n_results=10, doc_type="policy", query_text=search_query, department=department
    )

    if not regulation_chunks or not policy_chunks:
        fallback_chunks = retrieve_relevant_chunks(query_embedding, n_results=16, query_text=search_query, department=department)
        regulation_chunks = regulation_chunks or [c for c in fallback_chunks if c["metadata"].get("doc_type") == "regulation"]
        policy_chunks = policy_chunks or [c for c in fallback_chunks if c["metadata"].get("doc_type") == "policy"]

    if not regulation_chunks and not policy_chunks:
        return {"gap_analysis": "No indexed documents were found. Upload a regulation and a policy document first.",
                "sources": []}

    regulation_chunks = rerank(regulation_query, regulation_chunks)
    policy_chunks = rerank(regulation_query, policy_chunks)
    chunks = regulation_chunks + policy_chunks

    try:
        gap_analysis = _map_reduce_gap_analysis(regulation_chunks, policy_chunks)
    except Exception as exc:
        return {
            "gap_analysis": f"Gap analysis could not be completed: {exc}",
            "sources": list(dict.fromkeys(c["metadata"]["doc_name"] for c in chunks)),
        }

    if session_id:
        sessions.append_turn(session_id, "gap", "user", f"[gap analysis requested for topic: {regulation_query}]")
        sessions.append_turn(session_id, "gap", "assistant", gap_analysis)

    return {"gap_analysis": gap_analysis, "sources": list(dict.fromkeys(c["metadata"]["doc_name"] for c in chunks))}


def chat_about_gap_report(question: str, session_id: str) -> str:
    """Follow-up chat against a previously generated gap analysis report, using
    session history so the user can ask 'what about clause 4?' etc."""
    history = sessions.history_as_prompt(session_id, "gap", max_turns=6)
    prompt = f"""{history}The user is asking a follow-up question about the gap analysis
report above. Answer using only that report and the prior conversation - do not invent
new gaps that weren't already identified.

FOLLOW-UP QUESTION:
{question}

ANSWER:"""
    answer = generate_answer(prompt)
    sessions.append_turn(session_id, "gap", "user", question)
    sessions.append_turn(session_id, "gap", "assistant", answer)
    return answer


def analyze_document(doc_name: str, doc_type: str) -> dict:
    """Full document analysis pipeline - summary, risk score, key terms, risky clauses, recommendations."""
    chunks = get_all_chunks_for_doc(doc_name)

    if not chunks:
        return {
            "doc_name": doc_name,
            "word_count": 0,
            "doc_category": "Unknown",
            "risk_level": "UNKNOWN",
            "risk_score": 0,
            "summary": "No content found for this document.",
            "key_terms": [],
            "risk_clauses": [],
            "recommendations": [],
        }

    full_text = " ".join(dict.fromkeys(c["text"] for c in chunks))  # dedupe parent-text repeats
    word_count = len(full_text.split())

    prompt = f"""You are an expert legal and compliance document analyst.
Analyze the following document and return a structured JSON response with exactly these fields:

{{
  "doc_category": "type of document e.g. Employment Policy, Legal Agreement, Regulation, Contract",
  "risk_level": "LOW or MEDIUM or HIGH or CRITICAL",
  "risk_score": a number from 0 to 100,
  "summary": "2-3 sentence plain language summary of the document",
  "key_terms": ["term1", "term2", "term3", "term4", "term5"],
  "risk_clauses": [
    {{"title": "clause name", "description": "why this is risky"}},
    {{"title": "clause name", "description": "why this is risky"}}
  ],
  "recommendations": [
    "recommendation 1",
    "recommendation 2",
    "recommendation 3"
  ]
}}

Rules:
- key_terms: extract 4-6 important legal/compliance terms found in the document
- risk_clauses: identify 2-4 risky or non-compliant sections
- recommendations: give 3-4 actionable steps
- Return ONLY the JSON, no extra text, no markdown code blocks

DOCUMENT ({doc_type}):
{full_text[:4000]}

JSON RESPONSE:"""

    try:
        parsed = extract_json(generate_answer(prompt, json_mode=True))

        return {
            "doc_name": doc_name,
            "word_count": word_count,
            "doc_category": parsed.get("doc_category", "Unknown"),
            "risk_level": parsed.get("risk_level", "UNKNOWN"),
            "risk_score": int(parsed.get("risk_score", 0)),
            "summary": parsed.get("summary", ""),
            "key_terms": parsed.get("key_terms", []),
            "risk_clauses": parsed.get("risk_clauses", []),
            "recommendations": parsed.get("recommendations", []),
        }

    except Exception as exc:
        return {
            "doc_name": doc_name,
            "word_count": word_count,
            "doc_category": doc_type.capitalize(),
            "risk_level": "UNKNOWN",
            "risk_score": 0,
            "summary": f"Analysis could not be completed: {exc}",
            "key_terms": [],
            "risk_clauses": [],
            "recommendations": [],
        }
