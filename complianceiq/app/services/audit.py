"""Audit trail: every question, answer, sources, user, timestamp - logged.
SQLite keeps this dependency-free and good enough at this scale."""
import sqlite3
import os
import json
from datetime import datetime, timezone

DB_PATH = os.path.join(os.getcwd(), "data", "audit.db")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


def _conn():
    return sqlite3.connect(DB_PATH)


def init_db():
    with _conn() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            user_email TEXT,
            department TEXT,
            action TEXT NOT NULL,
            question TEXT,
            answer TEXT,
            sources TEXT,
            session_id TEXT
        )""")


init_db()


def log_event(action: str, user_email: str = None, department: str = None,
              question: str = None, answer: str = None,
              sources: list = None, session_id: str = None):
    with _conn() as c:
        c.execute(
            "INSERT INTO audit_log (timestamp, user_email, department, action, "
            "question, answer, sources, session_id) VALUES (?,?,?,?,?,?,?,?)",
            (
                datetime.now(timezone.utc).isoformat(),
                user_email, department, action,
                question, answer,
                json.dumps(sources or []),
                session_id,
            ),
        )


def get_recent(limit: int = 200, department: str = None) -> list[dict]:
    with _conn() as c:
        c.row_factory = sqlite3.Row
        if department:
            rows = c.execute(
                "SELECT * FROM audit_log WHERE department=? ORDER BY id DESC LIMIT ?",
                (department, limit),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]


def export_csv() -> str:
    import csv
    import io
    rows = get_recent(limit=10000)
    buf = io.StringIO()
    if rows:
        writer = csv.DictWriter(buf, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return buf.getvalue()
