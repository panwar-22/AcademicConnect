"""Safe initial administrator bootstrap CLI (for environments with public registration disabled).

Reads credentials from environment variables or interactive prompts (never CLI args):
  ADMIN_EMAIL=<email> ADMIN_NAME=<full name> ADMIN_PASSWORD=<strong password> python -m app.cli.bootstrap_admin
"""

import getpass
import os
import sys
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.security import hash_password
from app.database.session import get_session_factory
from app.models.enums import UserRole, VerificationClaimType, VerificationStatus
from app.models.user import User, UserRoleGrant
from app.models.verification import VerificationClaim
from app.services.audit_service import record_audit_event


def _validate_password(password: str) -> None:
    if (
        len(password) < 8
        or len(password) > 128
        or not any(ch.isalpha() for ch in password)
        or not any(ch.isdigit() for ch in password)
    ):
        raise ValueError(
            "ADMIN_PASSWORD must be 8-128 characters and include at least one letter and one number."
        )


def bootstrap_admin(email: str, full_name: str, password: str) -> None:
    normalized_email = email.strip().lower()
    cleaned_name = full_name.strip()
    if "@" not in normalized_email or len(cleaned_name) < 2:
        raise ValueError("Valid ADMIN_EMAIL and ADMIN_NAME (>= 2 chars) are required.")
    _validate_password(password)

    with get_session_factory()() as db:
        existing = db.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            print(f"Account already exists for {normalized_email}; refusing to overwrite.")
            sys.exit(1)

        now = datetime.now(timezone.utc)
        user = User(
            full_name=cleaned_name,
            email=normalized_email,
            password_hash=hash_password(password),
            is_active=True,
            is_email_verified=True,
            email_verified_at=now,
        )
        db.add(user)
        db.flush()

        db.add(UserRoleGrant(user_id=user.id, role=UserRole.PLATFORM_ADMIN.value))
        db.add(
            VerificationClaim(
                subject_user_id=user.id,
                claim_type=VerificationClaimType.EMAIL.value,
                status=VerificationStatus.VERIFIED.value,
                reviewed_at=now,
                review_note="Bootstrapped initial administrator via CLI.",
            )
        )
        record_audit_event(
            db,
            actor_user_id=user.id,
            action="PLATFORM_ADMIN_BOOTSTRAPPED_VIA_CLI",
            target_type="USER",
            target_id=user.id,
        )
        db.commit()
        print(f"Bootstrapped initial PLATFORM_ADMIN account for {normalized_email}.")


def main() -> None:
    email = os.environ.get("ADMIN_EMAIL") or input("Admin email: ")
    full_name = os.environ.get("ADMIN_NAME") or input("Admin full name: ")
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    try:
        bootstrap_admin(email, full_name, password)
    except ValueError as exc:
        print(f"Error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
