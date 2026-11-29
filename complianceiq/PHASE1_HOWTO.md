# ComplianceIQ — Phase 1 How-To

Phase 1 delivers **A. Production RAG Core**, **B. Qdrant migration**, **C. Multi-provider
LLM resilience**, and **D. Conversational chat (both tabs)**.

## 1. Install
```bash
pip install -r requirements.txt --break-system-packages
```

## 2. Get free API keys (~15 min total)
| Provider | Where | Env var |
|---|---|---|
| Google Gemini | https://aistudio.google.com/apikey | `GOOGLE_API_KEY` |
| Groq | https://console.groq.com/keys | `GROQ_API_KEY` |
| Cohere | https://dashboard.cohere.com/api-keys | `COHERE_API_KEY` |
| NVIDIA NIM | https://build.nvidia.com | `NVIDIA_API_KEY` |
| Mistral | https://console.mistral.ai/api-keys | `MISTRAL_API_KEY` |

Only Gemini is required to boot the app; the rest are optional fallbacks — the router
skips any provider with no key configured. You can put multiple comma-separated keys
in any var for in-provider rotation, e.g. `GOOGLE_API_KEY=key1,key2`.

## 3. Qdrant
- **Fastest for now:** leave `QDRANT_URL` blank — the app auto-creates a local
  on-disk Qdrant store at `data/qdrant_local/`, no signup needed.
- **For real deployment:** create a free cluster at https://cloud.qdrant.io, then set
  `QDRANT_URL` and `QDRANT_API_KEY` in `.env`.

## 4. Copy `.env.example` to `.env` and fill in keys, then run:
```bash
uvicorn app.main:app --reload
```

## 5. What changed vs. your old code
- `services/vectorstore.py` — ChromaDB → Qdrant, hybrid (vector+BM25) search,
  Reciprocal Rank Fusion, MMR dedup, adaptive score-gap cutoff, parent-chunk expansion.
- `services/chunker.py` — section-aware splitting (numbered clauses/articles) +
  hierarchical parent/child chunks.
- `services/llm_router.py` — new. 5-provider failover chain with per-provider key
  rotation; embedding fallback to local `sentence-transformers` if Gemini embeddings fail.
- `services/reranker.py` — new. Cross-encoder reranking, HyDE query rewriting for
  vague questions, post-generation faithfulness check.
- `services/sessions.py` — new. In-memory multi-turn session store for both chat tabs.
- `services/rag.py` — rewritten to use all of the above, plus map-reduce synthesis for
  gap analysis (extract-then-synthesize across many chunks instead of one big stuffed prompt).
- `routes/query.py` / `models/schemas.py` — new `/api/session/new` and
  `/api/gap-analysis/chat` endpoints; `session_id` threaded through query + gap-analysis.

## 6. Frontend
Your existing `frontend/streamlit_app.py` still points at the old single-turn
`/api/query` and `/api/gap-analysis` endpoints and will keep working unmodified
(session_id is optional — omit it and the backend creates one per call). Wiring the
Streamlit UI into actual chat bubbles + `st.session_state` for multi-turn history is a
frontend-only change I can do next if you want it as part of Phase 1 wrap-up, since it
doesn't touch the backend contract.

## Not yet done (queued for Phase 1 completion / verification)
- Small eval harness (labeled Q&A + RAGAS-style scoring) — not built yet.
- Streamlit UI chat bubbles for both tabs — backend is chat-ready, UI still single-turn.
- End-to-end test run against a live Qdrant/Gemini key (untested in this sandbox — no
  network access to Google/Groq/Qdrant Cloud here, so this is unverified against live APIs).
