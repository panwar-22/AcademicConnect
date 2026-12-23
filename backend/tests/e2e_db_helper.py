"""Isolated test-only CLI helper for Playwright E2E tests (never used by the HTTP API).

Supports:
  python -m tests.e2e_db_helper verify-email <email>
  python -m tests.e2e_db_helper grant-admin <email>
  python -m tests.e2e_db_helper cleanup <email_prefix>
"""

import sys

from sqlalchemy import delete, select

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.models.audit import AuditLog
from app.models.collaboration import Application, Connection, Invitation, Notification
from app.models.enums import UserRole, VerificationClaimType, VerificationStatus
from app.models.expert import ExpertProfile
from app.models.organization import Organization
from app.models.outbox import EmailOutbox
from app.models.user import User, UserRoleGrant
from app.models.verification import VerificationClaim


def _require_non_prod_and_example_email(value: str) -> None:
    if get_settings().is_production_like:
        raise RuntimeError("e2e_db_helper is forbidden in staging/production.")
    if not value.startswith("e2e_"):
        raise RuntimeError("e2e_db_helper only operates on synthetic 'e2e_*' accounts.")


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit("Usage: e2e_db_helper <verify-email|grant-admin|cleanup> <arg>")
    cmd, arg = sys.argv[1], sys.argv[2]
    _require_non_prod_and_example_email(arg)

    with get_session_factory()() as db:
        if cmd == "verify-email":
            user = db.scalar(select(User).where(User.email == arg))
            if user is None:
                raise SystemExit(f"User not found: {arg}")
            user.is_email_verified = True
            claim = db.scalar(
                select(VerificationClaim).where(
                    VerificationClaim.subject_user_id == user.id,
                    VerificationClaim.claim_type == VerificationClaimType.EMAIL.value,
                )
            )
            if claim is not None:
                claim.status = VerificationStatus.VERIFIED.value
            db.commit()
        elif cmd == "grant-admin":
            user = db.scalar(select(User).where(User.email == arg))
            if user is None:
                raise SystemExit(f"User not found: {arg}")
            exists = db.scalar(
                select(UserRoleGrant).where(
                    UserRoleGrant.user_id == user.id,
                    UserRoleGrant.role == UserRole.PLATFORM_ADMIN.value,
                )
            )
            if exists is None:
                db.add(UserRoleGrant(user_id=user.id, role=UserRole.PLATFORM_ADMIN.value))
            db.commit()
        elif cmd == "cleanup":
            users = list(db.scalars(select(User).where(User.email.like(f"{arg}%@example.com"))).all())
            for u in users:
                db.execute(delete(Notification).where(Notification.user_id == u.id))
                db.execute(delete(Connection).where((Connection.requester_user_id == u.id) | (Connection.recipient_user_id == u.id)))
                expert_ids = list(db.scalars(select(ExpertProfile.id).where(ExpertProfile.user_id == u.id)).all())
                if expert_ids:
                    db.execute(delete(Application).where(Application.expert_profile_id.in_(expert_ids)))
                    db.execute(delete(Invitation).where(Invitation.expert_profile_id.in_(expert_ids)))
                db.execute(delete(Organization).where(Organization.created_by_user_id == u.id))
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == u.id))
                db.execute(delete(EmailOutbox).where(EmailOutbox.recipient_email == u.email))
                db.delete(u)
            db.commit()
        else:
            raise SystemExit(f"Unknown command: {cmd}")


if __name__ == "__main__":
    main()
