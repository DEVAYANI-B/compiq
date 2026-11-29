"""
Multi-provider LLM router with two-tier resilience:
  1. Rotate through multiple API keys *within* a provider.
  2. Fall back to the *next provider* if a provider is fully exhausted/down.

Order: Gemini -> Groq -> Cohere -> NVIDIA NIM -> Mistral

Latency safeguards:
  - Every provider call has a hard timeout (LLM_CALL_TIMEOUT, seconds).
  - The whole fallback chain has a total budget (LLM_TOTAL_TIMEOUT) so a request
    never outlives the frontend's HTTP timeout.
  - A provider that fails is put on cooldown (LLM_COOLDOWN) and skipped by
    later calls, so we don't pay the same failure on every request.
  - Gemini's SDK auto-retries are disabled; fallback is handled here instead.

Each provider reads a comma-separated list of keys from its env var, e.g.:
  GOOGLE_API_KEY=key1,key2

Usage:
    from app.services.llm_router import generate_answer
    text = generate_answer(prompt)
    json_text = generate_answer(prompt, json_mode=True)
"""
import json
import logging
import os
import re
import threading
import time

import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("llm_router")

CALL_TIMEOUT = float(os.getenv("LLM_CALL_TIMEOUT", "25"))
TOTAL_TIMEOUT = float(os.getenv("LLM_TOTAL_TIMEOUT", "55"))
COOLDOWN = float(os.getenv("LLM_COOLDOWN", "120"))

_http = requests.Session()


def _keys(env_var: str) -> list[str]:
    raw = os.getenv(env_var, "")
    return [k.strip() for k in raw.split(",") if k.strip()]


class ProviderExhausted(Exception):
    pass


# ---------------- circuit breaker ----------------
_cooldown_until: dict[str, float] = {}
_cooldown_lock = threading.Lock()


def _on_cooldown(name: str) -> bool:
    with _cooldown_lock:
        return _cooldown_until.get(name, 0) > time.monotonic()


def _trip(name: str):
    with _cooldown_lock:
        _cooldown_until[name] = time.monotonic() + COOLDOWN


def _reset(name: str):
    with _cooldown_lock:
        _cooldown_until.pop(name, None)


# ---------------- providers ----------------
class _GeminiProvider:
    name = "gemini"

    def __init__(self):
        self.keys = _keys("GOOGLE_API_KEY")
        self.models = [m for m in dict.fromkeys([
            os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            os.getenv("GEMINI_MODEL_FALLBACK", "gemini-3.5-flash"),
        ]) if m]
        self._clients = {}

    def _client(self, key: str, timeout: float):
        from google import genai
        from google.genai import types
        ms = int(timeout * 1000)
        cache_key = (key, ms)
        if cache_key not in self._clients:
            self._clients[cache_key] = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(
                    timeout=ms,
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )
        return self._clients[cache_key]

    def generate(self, prompt: str, timeout: float, json_mode: bool) -> str:
        if not self.keys:
            raise ProviderExhausted("no gemini keys configured")
        from google.genai import types
        deadline = time.monotonic() + timeout
        last_err = None
        for key in self.keys:
            for model in self.models:
                remaining = deadline - time.monotonic()
                if remaining < 2:
                    raise ProviderExhausted(f"gemini out of time: {last_err}")
                cfg = {}
                if json_mode:
                    cfg["response_mime_type"] = "application/json"
                # Gemini models "think" before answering by default, which can add
                # 10-20s per call. Keep thinking low - these are retrieval tasks.
                if model.startswith("gemini-2.5"):
                    cfg["thinking_config"] = types.ThinkingConfig(
                        thinking_budget=int(os.getenv("GEMINI_THINKING_BUDGET", "0"))
                    )
                else:
                    cfg["thinking_config"] = types.ThinkingConfig(
                        thinking_level=os.getenv("GEMINI_THINKING_LEVEL", "low")
                    )
                try:
                    resp = self._client(key, remaining).models.generate_content(
                        model=model, contents=prompt,
                        config=types.GenerateContentConfig(**cfg) if cfg else None,
                    )
                    if resp and resp.text:
                        return resp.text
                except Exception as e:
                    last_err = e
                    logger.warning(f"gemini failed ({model}): {e}")
        raise ProviderExhausted(f"gemini exhausted: {last_err}")


class _OpenAICompatProvider:
    """Groq, NVIDIA NIM and Mistral all speak the OpenAI chat-completions format."""

    def __init__(self, name, key_env, model_env, default_model, url, supports_json=True):
        self.name = name
        self.keys = _keys(key_env)
        self.model = os.getenv(model_env, default_model)
        self.url = url
        self.supports_json = supports_json

    def generate(self, prompt: str, timeout: float, json_mode: bool) -> str:
        if not self.keys:
            raise ProviderExhausted(f"no {self.name} keys configured")
        deadline = time.monotonic() + timeout
        last_err = None
        for key in self.keys:
            remaining = deadline - time.monotonic()
            if remaining < 2:
                break
            body = {"model": self.model, "messages": [{"role": "user", "content": prompt}]}
            if json_mode and self.supports_json:
                body["response_format"] = {"type": "json_object"}
            try:
                r = _http.post(self.url, headers={"Authorization": f"Bearer {key}"},
                               json=body, timeout=remaining)
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"]
            except Exception as e:
                last_err = e
                logger.warning(f"{self.name} key failed: {_short_err(e)}")
        raise ProviderExhausted(f"{self.name} exhausted: {_short_err(last_err)}")


class _CohereProvider:
    name = "cohere"

    def __init__(self):
        self.keys = _keys("COHERE_API_KEY")
        self.model = os.getenv("COHERE_MODEL", "command-a-03-2025")

    def generate(self, prompt: str, timeout: float, json_mode: bool) -> str:
        if not self.keys:
            raise ProviderExhausted("no cohere keys configured")
        deadline = time.monotonic() + timeout
        last_err = None
        for key in self.keys:
            remaining = deadline - time.monotonic()
            if remaining < 2:
                break
            body = {"model": self.model, "messages": [{"role": "user", "content": prompt}]}
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            try:
                r = _http.post("https://api.cohere.com/v2/chat",
                               headers={"Authorization": f"Bearer {key}"},
                               json=body, timeout=remaining)
                r.raise_for_status()
                data = r.json()
                return "".join(part.get("text", "") for part in data["message"]["content"])
            except Exception as e:
                last_err = e
                logger.warning(f"cohere key failed: {_short_err(e)}")
        raise ProviderExhausted(f"cohere exhausted: {_short_err(last_err)}")


def _short_err(e) -> str:
    """Include the provider's error body (e.g. 'model not found') - not just the status code."""
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return f"{e.response.status_code}: {e.response.text[:200]}"
    return str(e)


_PROVIDERS = [
    _GeminiProvider(),
    _OpenAICompatProvider("groq", "GROQ_API_KEY", "GROQ_MODEL", "openai/gpt-oss-120b",
                          "https://api.groq.com/openai/v1/chat/completions"),
    _CohereProvider(),
    _OpenAICompatProvider("nvidia", "NVIDIA_API_KEY", "NVIDIA_MODEL", "mistralai/mistral-large-4-1t-a52b",
                          "https://integrate.api.nvidia.com/v1/chat/completions", supports_json=False),
    _OpenAICompatProvider("mistral", "MISTRAL_API_KEY", "MISTRAL_MODEL", "mistral-small-latest",
                          "https://api.mistral.ai/v1/chat/completions"),
]


def generate_answer(prompt: str, json_mode: bool = False, total_timeout: float | None = None) -> str:
    """Try each provider in order within a total time budget. Providers that
    recently failed are skipped (unless every provider is on cooldown)."""
    budget = total_timeout or TOTAL_TIMEOUT
    deadline = time.monotonic() + budget
    errors = []

    available = [p for p in _PROVIDERS if p.keys and not _on_cooldown(p.name)]
    if not available:  # everything is cooling down - give them all another try
        available = [p for p in _PROVIDERS if p.keys]

    for provider in available:
        remaining = deadline - time.monotonic()
        if remaining < 2:
            errors.append("total time budget exceeded")
            break
        try:
            text = provider.generate(prompt, timeout=min(CALL_TIMEOUT, remaining), json_mode=json_mode)
            if text:
                _reset(provider.name)
                logger.info(f"LLM answered by {provider.name}")
                return text
        except Exception as e:
            errors.append(f"{provider.name}: {e}")
            _trip(provider.name)
    raise RuntimeError("All LLM providers failed: " + " | ".join(errors))


def extract_json(raw: str) -> dict:
    """Parse JSON from an LLM reply, tolerating markdown fences or extra prose."""
    raw = raw.strip()
    try:
        return json.loads(raw)
    except Exception:
        pass
    fenced = re.search(r"```(?:json)?\s*(.*?)```", raw, re.S)
    if fenced:
        try:
            return json.loads(fenced.group(1))
        except Exception:
            pass
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        return json.loads(raw[start:end + 1])
    raise ValueError("model did not return JSON")


# ---- Embedding fallback chain ----

def generate_embedding_with_fallback(text: str) -> list[float]:
    """Gemini embeddings (with key rotation). The local model is only used if it
    matches the collection's vector size - otherwise Qdrant would reject it."""
    from app.services.embeddings import generate_query_embedding, EmbeddingError
    try:
        return generate_query_embedding(text)
    except EmbeddingError as e:
        if int(os.getenv("EMBED_DIM", "3072")) == 384:
            logger.warning(f"Gemini embedding failed, using local model: {e}")
            return _local_embedding(text)
        raise


_LOCAL_MODEL = None


def _local_embedding(text: str) -> list[float]:
    global _LOCAL_MODEL
    if _LOCAL_MODEL is None:
        from sentence_transformers import SentenceTransformer
        _LOCAL_MODEL = SentenceTransformer("all-MiniLM-L6-v2")
    return _LOCAL_MODEL.encode(text).tolist()
