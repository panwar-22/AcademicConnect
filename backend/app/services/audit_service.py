import uuid

from sqlalchemy.orm import Session

from app.models.audit import AuditLog


def record_audit_event(
    db: Session,
    *,
    action: str,
    target_type: str,
    target_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    metadata: dict | None = None,
    ip_hash: str | None = None,
    request_id: str | None = None,
) -> AuditLog:
    """Append an audit log row inside the caller's database transaction.

    Never pass passwords, raw tokens, cookies, or sensitive PII inside metadata.
    """
    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        metadata_json=metadata,
        ip_hash=ip_hash,
        request_id=request_id,
    )
    db.add(entry)
    return entry
