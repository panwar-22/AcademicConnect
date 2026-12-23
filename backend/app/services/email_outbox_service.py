import logging
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.email import EmailDeliveryError, EmailMessage, EmailProvider
from app.core.logging import redact_sensitive
from app.models.enums import EmailOutboxStatus
from app.models.outbox import EmailOutbox

logger = logging.getLogger(__name__)

_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_URI_PATTERN = re.compile(r"(?i)\b[a-z][a-z0-9+.\-]*://\S+")


def sanitize_outbox_error(exc: Exception, max_length: int = 240) -> str:
    """Return a concise diagnostic string stripped of secrets, URIs, tokens, and email PII."""
    exc_type = type(exc).__name__
    raw = str(exc) or ""
    cleaned = redact_sensitive(raw)
    cleaned = _URI_PATTERN.sub("[URI]", cleaned)
    cleaned = _EMAIL_PATTERN.sub("[EMAIL]", cleaned)
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return exc_type[:max_length]
    prefix = f"{exc_type}: "
    remaining = max(0, max_length - len(prefix))
    return f"{prefix}{cleaned[:remaining]}" if remaining > 0 else exc_type[:max_length]


def enqueue_email(
    db: Session,
    *,
    to: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
    template_name: str = "generic",
    max_attempts: int = 5,
) -> EmailOutbox:
    """Queue an email inside the caller's DB transaction. Never calls external network I/O."""
    row = EmailOutbox(
        recipient_email=to,
        template_name=template_name,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        status=EmailOutboxStatus.PENDING.value,
        attempts=0,
        max_attempts=max_attempts,
        next_attempt_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()
    return row


def _attempt_send(db: Session, row: EmailOutbox, email_provider: EmailProvider) -> bool:
    now = datetime.now(timezone.utc)
    row.attempts += 1
    try:
        result = email_provider.send(
            EmailMessage(
                to=row.recipient_email,
                subject=row.subject,
                text_body=row.text_body,
                html_body=row.html_body,
                template_name=row.template_name,
                idempotency_key=f"outbox-{row.id}",
            )
        )
        row.status = EmailOutboxStatus.SENT.value
        row.provider_message_id = result.message_id
        row.sent_at = now
        row.last_error = None
        db.commit()
        return True
    except (EmailDeliveryError, Exception) as exc:
        # Never store secrets, URIs, tokens, email addresses, or bodies inside last_error.
        row.last_error = sanitize_outbox_error(exc)
        if row.attempts >= row.max_attempts:
            row.status = EmailOutboxStatus.DEAD_LETTER.value
        else:
            row.status = EmailOutboxStatus.FAILED.value
            backoff_seconds = min(3600, 60 * (2 ** (row.attempts - 1)))
            row.next_attempt_at = now + timedelta(seconds=backoff_seconds)
        db.commit()
        logger.warning(
            "Outbox delivery failed outbox_id=%s template=%s status=%s attempts=%s",
            row.id,
            row.template_name,
            row.status,
            row.attempts,
        )
        return False


def dispatch_outbox_ids(
    db: Session,
    outbox_ids: list[uuid.UUID],
    email_provider: EmailProvider,
) -> tuple[int, int]:
    """Dispatch specific already-committed outbox rows OUTSIDE the originating transaction.

    When email_provider is disabled (staging without a verified domain), rows stay PENDING
    with attempts=0 and no retries/logs containing tokens are generated.
    """
    if getattr(email_provider, "is_disabled", False):
        logger.info("Outbox dispatch skipped: email provider is disabled (queued=%s).", len(outbox_ids))
        return 0, 0
    sent = 0
    failed = 0
    for oid in outbox_ids:
        row = db.get(EmailOutbox, oid)
        if row is None or row.status == EmailOutboxStatus.SENT.value:
            continue
        if _attempt_send(db, row, email_provider):
            sent += 1
        else:
            failed += 1
    return sent, failed


def dispatch_due_outbox(
    db: Session,
    email_provider: EmailProvider,
    limit: int = 50,
) -> tuple[int, int]:
    """Worker/cron entry point: sends all due PENDING/FAILED outbox emails."""
    if getattr(email_provider, "is_disabled", False):
        logger.info("Outbox worker skipped: email provider is disabled.")
        return 0, 0
    now = datetime.now(timezone.utc)
    rows = list(
        db.scalars(
            select(EmailOutbox)
            .where(
                EmailOutbox.status.in_([EmailOutboxStatus.PENDING.value, EmailOutboxStatus.FAILED.value]),
                EmailOutbox.next_attempt_at <= now,
            )
            .order_by(EmailOutbox.next_attempt_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
    )
    sent = 0
    failed = 0
    for row in rows:
        if _attempt_send(db, row, email_provider):
            sent += 1
        else:
            failed += 1
    return sent, failed
