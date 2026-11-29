"""Slack digest via Incoming Webhook (no bot/app approval needed).
Set SLACK_WEBHOOK_URL in .env. If unset, send_digest is a safe no-op."""
import os
import requests


def send_digest(title: str, summary: str, link: str = None) -> bool:
    webhook_url = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    if not webhook_url:
        return False

    text = f"*{title}*\n{summary[:2500]}"
    if link:
        text += f"\n<{link}|Open ComplianceIQ>"

    resp = requests.post(webhook_url, json={"text": text}, timeout=10)
    return resp.status_code == 200


def send_email_digest(to_email: str, subject: str, body: str) -> bool:
    """Optional SMTP fallback if no Slack webhook - uses env SMTP config."""
    smtp_host = os.getenv("SMTP_HOST")
    if not smtp_host:
        return False
    import smtplib
    from email.mime.text import MIMEText

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = os.getenv("SMTP_FROM", "complianceiq@localhost")
    msg["To"] = to_email

    with smtplib.SMTP(smtp_host, int(os.getenv("SMTP_PORT", "587"))) as server:
        server.starttls()
        server.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD"))
        server.send_message(msg)
    return True
