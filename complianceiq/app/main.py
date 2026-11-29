import logging

from fastapi import FastAPI

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
from app.routes.upload import router as upload_router
from app.routes.query import router as query_router
from app.routes.governance import router as governance_router
from app.services.scheduler import start_scheduler

app = FastAPI(
    title="ComplianceIQ",
    description="Intelligent Legal Compliance Assistant powered by Google Gemini + RAG",
    version="2.0.0"
)

app.include_router(upload_router, prefix="/api", tags=["Upload"])
app.include_router(query_router, prefix="/api", tags=["Query"])
app.include_router(governance_router, prefix="/api", tags=["Governance"])


@app.on_event("startup")
def _startup():
    # Load the reranker model in the background so the first query isn't slow.
    import threading
    from app.services.reranker import warmup
    threading.Thread(target=warmup, daemon=True).start()
    try:
        start_scheduler()
    except Exception:
        pass  # non-fatal - scheduled digests are a nice-to-have, not core path


@app.get("/")
def root():
    return {"message": "ComplianceIQ API is running", "version": "2.0.0"}
