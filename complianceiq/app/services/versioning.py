"""Document version tracking. Hashes content on upload; if a doc_name is
re-uploaded with different content, it's stored as a new version, and the
previous gap-analysis report (if any) can be diffed against the new one."""
import sqlite3
import os
import hashlib
from datetime import datetime, timezone

DB_PATH = os.path.join(os.getcwd(), "data", "versions.db")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


def _conn():
    return sqlite3.connect(DB_PATH)


def init_db():
    with _conn() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS doc_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_name TEXT NOT NULL,
            version INTEGER NOT NULL,
            content_hash TEXT NOT NULL,
            uploaded_at TEXT NOT NULL
        )""")
        c.execute("""
        CREATE TABLE IF NOT EXISTS gap_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            regulation_doc TEXT,
            policy_doc TEXT,
            policy_version INTEGER,
            report_text TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")


init_db()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def register_version(doc_name: str, text: str) -> dict:
    """Registers a version; returns {'version': int, 'is_new_content': bool}."""
    h = content_hash(text)
    with _conn() as c:
        c.row_factory = sqlite3.Row
        rows = c.execute(
            "SELECT * FROM doc_versions WHERE doc_name=? ORDER BY version DESC LIMIT 1",
            (doc_name,),
        ).fetchall()
        if rows and rows[0]["content_hash"] == h:
            return {"version": rows[0]["version"], "is_new_content": False}

        next_version = (rows[0]["version"] + 1) if rows else 1
        c.execute(
            "INSERT INTO doc_versions (doc_name, version, content_hash, uploaded_at) VALUES (?,?,?,?)",
            (doc_name, next_version, h, datetime.now(timezone.utc).isoformat()),
        )
        return {"version": next_version, "is_new_content": True}


def save_gap_report(topic: str, regulation_doc: str, policy_doc: str,
                     policy_version: int, report_text: str):
    with _conn() as c:
        c.execute(
            "INSERT INTO gap_reports (topic, regulation_doc, policy_doc, policy_version, "
            "report_text, created_at) VALUES (?,?,?,?,?,?)",
            (topic, regulation_doc, policy_doc, policy_version, report_text,
             datetime.now(timezone.utc).isoformat()),
        )


def get_previous_report(topic: str, policy_doc: str, before_version: int) -> str | None:
    with _conn() as c:
        c.row_factory = sqlite3.Row
        row = c.execute(
            "SELECT report_text FROM gap_reports WHERE topic=? AND policy_doc=? "
            "AND policy_version < ? ORDER BY policy_version DESC LIMIT 1",
            (topic, policy_doc, before_version),
        ).fetchone()
        return row["report_text"] if row else None


def diff_reports(old_report: str, new_report: str) -> str:
    """LLM-based semantic diff between two gap analysis reports."""
    from app.services.llm_router import generate_answer
    prompt = f"""Compare these two compliance gap analysis reports for the same policy at different versions.

Identify clearly, in three short sections:
## Gaps Resolved
## Gaps Still Open
## New Gaps Introduced

PREVIOUS REPORT:
{old_report}

CURRENT REPORT:
{new_report}

DIFF SUMMARY:"""
    return generate_answer(prompt)
