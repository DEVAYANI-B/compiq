"""
Minimal in-memory session/conversation manager (per-process; fine for a
single-instance Streamlit/Railway demo). Swap the dict for Redis later if you
need multi-instance persistence.
"""
import time
import uuid

_SESSIONS: dict[str, dict] = {}
SESSION_TTL_SECONDS = 60 * 60 * 4  # 4 hours


def new_session(user: str = "anonymous") -> str:
    sid = str(uuid.uuid4())
    _SESSIONS[sid] = {"user": user, "qa_history": [], "gap_history": [], "created": time.time()}
    return sid


def _get_or_create(session_id: str | None, user: str = "anonymous") -> str:
    if session_id and session_id in _SESSIONS:
        return session_id
    return new_session(user)


def append_turn(session_id: str, tab: str, role: str, content: str):
    """tab is 'qa' or 'gap'."""
    key = "qa_history" if tab == "qa" else "gap_history"
    _SESSIONS.setdefault(session_id, {"user": "anonymous", "qa_history": [], "gap_history": [], "created": time.time()})
    _SESSIONS[session_id][key].append({"role": role, "content": content, "ts": time.time()})


def get_history(session_id: str, tab: str, max_turns: int = 8) -> list[dict]:
    key = "qa_history" if tab == "qa" else "gap_history"
    sess = _SESSIONS.get(session_id)
    if not sess:
        return []
    return sess[key][-max_turns:]


def history_as_prompt(session_id: str, tab: str, max_turns: int = 8) -> str:
    turns = get_history(session_id, tab, max_turns)
    if not turns:
        return ""
    lines = [f"{t['role'].upper()}: {t['content']}" for t in turns]
    return "PREVIOUS CONVERSATION:\n" + "\n".join(lines) + "\n\n"


def cleanup_expired():
    now = time.time()
    expired = [sid for sid, s in _SESSIONS.items() if now - s["created"] > SESSION_TTL_SECONDS]
    for sid in expired:
        _SESSIONS.pop(sid, None)
