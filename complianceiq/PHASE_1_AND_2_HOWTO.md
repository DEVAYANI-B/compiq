# ComplianceIQ — Phase 1 + Phase 2 How-To

## PHASE 1 — Production RAG core, Qdrant, multi-provider LLM, chat

### 1. Install
```bash
pip install -r requirements.txt --break-system-packages
```

### 2. Free API keys (~15 min)
| Provider | Where | Env var |
|---|---|---|
| Google Gemini (required) | https://aistudio.google.com/apikey | `GOOGLE_API_KEY` |
| Groq | https://console.groq.com/keys | `GROQ_API_KEY` |
| Cohere | https://dashboard.cohere.com/api-keys | `COHERE_API_KEY` |
| NVIDIA NIM | https://build.nvidia.com | `NVIDIA_API_KEY` |
| Mistral | https://console.mistral.ai/api-keys | `MISTRAL_API_KEY` |

Only Gemini is mandatory. Missing providers are skipped automatically by the router.
Comma-separate multiple keys in one var for in-provider rotation.

### 3. Qdrant
- **Fastest:** leave `QDRANT_URL` blank → auto local on-disk store at `data/qdrant_local/`.
- **Real deployment:** free cluster at https://cloud.qdrant.io → set `QDRANT_URL` + `QDRANT_API_KEY`.

### 4. Run
```bash
cp .env.example .env   # fill in keys
uvicorn app.main:app --reload
streamlit run frontend/streamlit_app.py
```

### 5. What Phase 1 changed
- `services/vectorstore.py` — ChromaDB → Qdrant; hybrid (vector+BM25) search, Reciprocal
  Rank Fusion, MMR dedup, adaptive score-gap cutoff, parent-chunk expansion.
- `services/chunker.py` — section-aware splitting (numbered clauses) + parent/child chunks.
- `services/llm_router.py` — 5-provider failover with per-provider key rotation.
- `services/reranker.py` — cross-encoder reranking, HyDE query rewriting, faithfulness check.
- `services/sessions.py` — in-memory multi-turn session store.
- `services/rag.py` — map-reduce gap-analysis synthesis; session-aware chat.
- `frontend/streamlit_app.py` — real chat UI (`st.chat_message`/`st.chat_input`) for both
  the Q&A tab and the Gap Analysis follow-up tab.
- `eval/run_eval.py` + `eval/eval_set.json` — minimal retrieval/answer quality scorer.
  Edit `eval_set.json` with real Q&A pairs from your docs, then: `python -m eval.run_eval`

### 6. Local test checklist
1. `uvicorn app.main:app --reload` → visit `http://localhost:8000/` → should return
   `{"message": "ComplianceIQ API is running", ...}`. If this fails, check the traceback —
   most likely cause is a missing package (re-run pip install) or Qdrant path permissions.
2. Upload a `.txt` doc via Streamlit sidebar → should show "✅ N chunks indexed".
   If it hangs, check Gemini key validity first (embeddings call).
3. Ask a question in the chat tab → should stream an answer with a Sources expander.
4. Run Gap Analysis with both a regulation and policy doc uploaded → check the report,
   then type a follow-up in the chat box below it (e.g. "summarize the critical ones").
5. `python -m eval.run_eval` → prints per-question scores + averages. Low scores point at
   retrieval, not the LLM — check `eval_set.json` matches your actual uploaded doc names.

### 7. Known limits (be upfront about these)
- `_scroll_all` / `list_indexed_documents` cap at 1000 points. Fine for demo-scale docs;
  beyond that, pagination needs adding — flag if your documents produce more chunks than this.
- Everything here is unverified against live network calls from the sandbox that built it —
  test locally before a real demo.

---

## PHASE 2 — Governance, exports, versioning, automation

### 1. Install additional dependencies (already appended to `requirements.txt`)
```bash
pip install -r requirements.txt --break-system-packages
```
New packages: `reportlab`, `python-docx`, `apscheduler`, plus the Groq/Cohere/Mistral/OpenAI
SDKs used by the LLM router.

### 2. RBAC — Streamlit native auth (Google OAuth)
Streamlit's built-in `st.login()` needs a `.streamlit/secrets.toml` (not `.env`) with an
`[auth]` section. Create `.streamlit/secrets.toml`:
```toml
[auth]
redirect_uri = "http://localhost:8501/oauth2callback"
cookie_secret = "a-random-long-string"
client_id = "YOUR_GOOGLE_OAUTH_CLIENT_ID"
client_secret = "YOUR_GOOGLE_OAUTH_CLIENT_SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```
To get a Google OAuth client ID/secret: https://console.cloud.google.com/apis/credentials
→ Create Credentials → OAuth client ID → Web application → add
`http://localhost:8501/oauth2callback` as an authorized redirect URI (and your deployed
Streamlit Cloud URL + `/oauth2callback` once deployed).

**No secrets.toml?** The app falls back to an open demo mode with a manual department
dropdown in the sidebar — fine for a Designathon demo where you don't want to fight OAuth
five minutes before presenting.

To map real users to departments, edit `DEPARTMENT_MAP` near the top of
`frontend/streamlit_app.py`:
```python
DEPARTMENT_MAP = {"legal.lead@company.com": "legal"}
```

### 3. Audit trail
Automatic — every `/api/query` and `/api/gap-analysis` call is logged to
`data/audit.db` (SQLite). View it in the new **🗂️ Audit Log** tab in Streamlit, filter by
department, or export the full log as CSV.

### 4. PDF / Word export
In the Gap Analysis tab, after a report is generated: **Export PDF** / **Export Word**
buttons appear alongside a **Diff vs previous version** button. No extra setup needed —
`reportlab` and `python-docx` are pure-Python, no external binaries required.

### 5. Document version tracking + diffing
Automatic on every upload — `services/versioning.py` hashes the extracted text; if you
re-upload a doc with the same name but changed content, it's stored as a new version.
The **Diff vs previous version** button in Gap Analysis compares the current report
against the most recent prior report for the same policy.

### 6. Slack digest (optional, not required for demo)
1. In any Slack workspace (a personal one is fine): **Apps → Incoming Webhooks → Add to Slack**
   → pick a channel → copy the Webhook URL.
2. Set `SLACK_WEBHOOK_URL` in `.env`.
3. Test manually: `python -c "from app.services.notifications import send_digest; send_digest('Test','Hello from ComplianceIQ')"`

Without a webhook URL set, `send_digest` is a safe no-op — nothing breaks.

### 7. Scheduled re-check
On backend startup, `apscheduler` runs a background job every `SCHEDULE_CHECK_INTERVAL_HOURS`
(default 24) that checks if any regulation doc's content changed since last check; if so,
it re-runs gap analysis against all indexed policies and pushes a Slack digest. To trigger
manually for a demo instead of waiting:
```python
from app.services.scheduler import run_now
run_now()
```

### 8. What Phase 2 added — file list
- `services/audit.py` — SQLite audit log + CSV export
- `services/access_control.py` — department config for RBAC
- `services/versioning.py` — hash-based version tracking + LLM-based report diffing
- `services/export.py` — PDF (reportlab) and Word (python-docx) export
- `services/notifications.py` — Slack webhook + optional SMTP email digest
- `services/scheduler.py` — APScheduler background re-check job
- `routes/governance.py` — `/api/export`, `/api/audit`, `/api/audit/export-csv`, `/api/diff`
- `routes/upload.py` — now tags uploads with department + registers version
- `frontend/streamlit_app.py` — login gate, department selector, export/diff buttons,
  new Audit Log tab

### 9. Local test checklist for Phase 2
1. Restart backend — startup log should show scheduler starting (or a silent skip, non-fatal).
2. Upload the same doc twice unmodified → second upload should register as same version
   (`is_new_content: false` in the response).
3. Change the doc content slightly, re-upload → new version number, confirm in
   `data/versions.db` if you want to inspect directly (`sqlite3 data/versions.db "select * from doc_versions;"`).
4. Run Gap Analysis → click Export PDF and Export Word → confirm both download and open.
5. Check the Audit Log tab → your Q&A and Gap Analysis calls should already be listed.
6. If you set up `.streamlit/secrets.toml`, confirm the Google sign-in flow completes and
   the department dropdown reflects `DEPARTMENT_MAP`.

### 10. Honest gaps in Phase 2 (flagging, not hiding)
- RBAC is now enforced **server-side**: `department` is threaded through
  `vectorstore.py`'s Qdrant filters (`_build_filter`), `rag.py`'s retrieval calls,
  `routes/query.py`, and sent by the frontend on every query/gap-analysis call - the
  same pattern as the existing `doc_type` filter. Uploads not tagged with a department
  before this patch (i.e. anything indexed under Phase 1 only) won't have a `department`
  field in their payload and won't match a department filter - re-upload old test docs
  after updating to Phase 2 if you want them to show up per-department.
- Scheduler re-check calls `compare_documents("full policy review", ...)` as a generic
  topic - for real use you'd want it to loop over the same topics you actually care about,
  not one generic pass.
- Slack/email digest is built but untested against a live webhook (no network access to
  Slack from this sandbox).
