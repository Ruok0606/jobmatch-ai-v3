"""Email notification service."""

import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)


async def send_email(to: str, subject: str, body: str, html: Optional[str] = None) -> bool:
    if not settings.enable_email or not settings.smtp_host:
        logger.debug("Email disabled or no SMTP host configured")
        return False
    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = settings.smtp_from or settings.smtp_user
        msg["To"] = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))
        if html:
            msg.attach(MIMEText(html, "html"))
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
            server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
        logger.info("Email sent to %s: %s", to, subject)
        return True
    except Exception as e:
        logger.error("Email send failed to %s: %s", to, e)
        return False


def format_status_change(job_title: str, company: str, old_status: str, new_status: str) -> dict:
    subject = f"Application Update: {job_title} at {company}"
    body = (f"Your application status has changed:\n\n"
            f"Position: {job_title} at {company}\n"
            f"Status: {old_status} → {new_status}\n\n"
            f"Log in to JobMatch AI to see details.")
    return {"subject": subject, "body": body}


def format_match_digest(matches: list, search_term: str) -> dict:
    count = len(matches)
    subject = f"{count} new matches for '{search_term}'"
    lines = [f"Found {count} job matches for '{search_term}':\n"]
    for m in matches[:10]:
        score = round(m.get("score", 0) * 100)
        job = m.get("job", {})
        lines.append(f"  • {score}% — {job.get('title', '?')} at {job.get('company', '?')}")
    if count > 10:
        lines.append(f"  ... and {count - 10} more")
    return {"subject": subject, "body": "\n".join(lines)}
