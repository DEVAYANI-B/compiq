"""Gemini embeddings with batching, key rotation and hard timeouts."""
import logging
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()
logger = logging.getLogger("embeddings")

MODEL = os.getenv("EMBED_MODEL", "models/gemini-embedding-001")
BATCH_SIZE = 100  # Gemini's max inputs per embed request
TIMEOUT_MS = int(float(os.getenv("EMBED_TIMEOUT", "30")) * 1000)

_KEYS = [k.strip() for k in os.getenv("GOOGLE_API_KEY", "").split(",") if k.strip()]
_CLIENTS = [
    genai.Client(
        api_key=k,
        http_options=types.HttpOptions(timeout=TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=2)),
    )
    for k in _KEYS
]


class EmbeddingError(RuntimeError):
    pass


def _embed(contents: list[str]) -> list[list[float]]:
    if not _CLIENTS:
        raise EmbeddingError("GOOGLE_API_KEY is not set")
    last_err = None
    for client in _CLIENTS:
        try:
            result = client.models.embed_content(model=MODEL, contents=contents)
            return [e.values for e in result.embeddings]
        except Exception as e:
            last_err = e
            logger.warning(f"embedding key failed: {e}")
    raise EmbeddingError(f"Gemini embeddings failed on all keys: {last_err}")


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    out = []
    for i in range(0, len(texts), BATCH_SIZE):
        out.extend(_embed(texts[i:i + BATCH_SIZE]))
    return out


def generate_query_embedding(query: str) -> list[float]:
    return _embed([query])[0]
