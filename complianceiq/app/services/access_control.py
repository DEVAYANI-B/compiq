"""
Role-based access config.

Maps a logged-in user's email -> department. Department determines which
doc_type/tag of documents they can see and query (enforced server-side in
vectorstore filters, not just hidden in the UI).

Edit DEPARTMENT_MAP for real users, or set ALLOW_UNMAPPED_AS="hr" etc. as
a default for anyone not explicitly listed (useful for a demo).
"""
import os

DEPARTMENT_MAP = {
    # "someone@company.com": "hr",
    # "legal.lead@company.com": "legal",
}

DEFAULT_DEPARTMENT = os.getenv("DEFAULT_DEPARTMENT", "hr")  # used for unmapped/demo users

DEPARTMENTS = ["hr", "legal", "data_privacy"]


def department_for(email: str | None) -> str:
    if not email:
        return DEFAULT_DEPARTMENT
    return DEPARTMENT_MAP.get(email.lower(), DEFAULT_DEPARTMENT)
