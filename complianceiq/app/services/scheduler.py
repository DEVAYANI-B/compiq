"""Lightweight scheduler using APScheduler. Periodically checks if any
regulation doc's content changed; if so, re-runs gap analysis against all
policies previously compared to it and pushes a Slack/email digest."""
import os
import logging
from apscheduler.schedulers.background import BackgroundScheduler

from app.services.vectorstore import list_indexed_documents, get_all_chunks_for_doc
from app.services.versioning import register_version, save_gap_report
from app.services.rag import compare_documents
from app.services.notifications import send_digest

logger = logging.getLogger("scheduler")
_scheduler = BackgroundScheduler()


def _run_scheduled_check():
    docs = list_indexed_documents()
    policies = [d for d in docs if d["type"] == "policy"]
    regulations = [d for d in docs if d["type"] == "regulation"]

    for reg in regulations:
        chunks = get_all_chunks_for_doc(reg["name"])
        full_text = " ".join(c["text"] for c in chunks)
        result = register_version(reg["name"], full_text)
        if not result["is_new_content"]:
            continue  # nothing changed

        logger.info(f"Regulation changed: {reg['name']} -> v{result['version']}, re-running gap analysis")
        for policy in policies:
            report = compare_documents("full policy review", session_id=None)
            save_gap_report(
                topic="scheduled-recheck", regulation_doc=reg["name"],
                policy_doc=policy["name"], policy_version=result["version"],
                report_text=report["gap_analysis"],
            )
            send_digest(
                title=f"ComplianceIQ: {reg['name']} updated",
                summary=f"Gap analysis re-run against {policy['name']}.\n\n{report['gap_analysis'][:1500]}",
            )


def start_scheduler():
    interval_hours = int(os.getenv("SCHEDULE_CHECK_INTERVAL_HOURS", "24"))
    if not _scheduler.running:
        _scheduler.add_job(_run_scheduled_check, "interval", hours=interval_hours, id="gap_recheck")
        _scheduler.start()
        logger.info(f"Scheduler started: checking every {interval_hours}h")


def run_now():
    """Manual trigger, e.g. from an admin button in the UI."""
    _run_scheduled_check()
