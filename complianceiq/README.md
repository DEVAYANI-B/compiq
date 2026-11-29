# ComplianceIQ - Intelligent Legal Compliance Assistant

RAG stack using Google Gemini for generation and embeddings, with Qdrant as the vector store.

Quick start

1. Create project folder and venv

```bash
python -m venv venv

venv\Scripts\activate

source venv/bin/activate
```

2. Install dependencies

```bash
pip install -r requirements.txt
```

3. Copy `.env.example` to `.env` and add your Google API key

4. Run backend (from `complianceiq` folder)

```bash
uvicorn app.main:app --reload --port 8080
```

The backend runs on http://127.0.0.1:8080. The frontend uses that address by default; set an `API_URL` env var to point it elsewhere.

5. Run frontend (new terminal)

```bash
streamlit run frontend/streamlit_app.py
```


## Deployment

The app has two parts, deployed separately, plus a hosted vector DB.

### 1. Qdrant Cloud (vector database)

Hosted servers wipe their disk on restart, so the local `data/qdrant_local` store won't persist.

1. Create a free cluster at https://cloud.qdrant.io
2. Copy the cluster URL and an API key; you'll use them as `QDRANT_URL` and `QDRANT_API_KEY`.

### 2. Backend on Render

1. https://render.com → New → Web Service → connect this GitHub repo
2. Root Directory: `complianceiq`
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Environment: add every variable from `.env.example` with your real values, including `QDRANT_URL` and `QDRANT_API_KEY`.
6. Deploy, then check `https://<your-service>.onrender.com/docs` loads.

Railway works the same way: it picks up the `Procfile` automatically.

### 3. Frontend on Streamlit Community Cloud

1. https://share.streamlit.io → Create app → pick this repo
2. Main file path: `complianceiq/frontend/streamlit_app.py`
3. Advanced settings → Secrets:

```toml
API_URL = "https://<your-service>.onrender.com/api"
```

To enable Google login, also add an `[auth]` section (see https://docs.streamlit.io/develop/concepts/connections/authentication) with
`redirect_uri = "https://<your-app>.streamlit.app/oauth2callback"`.

### Notes

- `audit.db` and `versions.db` (SQLite) live on the server disk and reset on free-tier restarts. Use a persistent disk (Render paid / Railway volume) to keep them.
- Render's free tier sleeps after ~15 minutes idle; the first request afterwards takes ~1 minute.
- The reranker loads a `sentence-transformers` model (PyTorch). If the backend runs out of memory on a 512 MB free instance, use a larger instance.
