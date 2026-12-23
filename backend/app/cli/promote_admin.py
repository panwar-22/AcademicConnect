"""Safe CLI helper to grant PLATFORM_ADMIN to an existing user account."""

import sys

from sqlalchemy import select

from app.database.session import get_session_factory
from app.models.enums import UserRole
from app.models.user import User, UserRoleGrant
from app.services.audit_service import record_audit_event


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python -m app.cli.promote_admin <user-email>")
        sys.exit(1)

    email = sys.argv[1].strip().lower()
    with get_session_factory()() as db:
        user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
        if user is None:
            print(f"No active user found for email: {email}")
            sys.exit(1)

        existing = db.scalar(
            select(UserRoleGrant).where(
                UserRoleGrant.user_id == user.id,
                UserRoleGrant.role == UserRole.PLATFORM_ADMIN.value,
                UserRoleGrant.revoked_at.is_(None),
            )
        )
        if existing is not None:
            print(f"{email} already holds PLATFORM_ADMIN.")
            return

        db.add(UserRoleGrant(user_id=user.id, role=UserRole.PLATFORM_ADMIN.value))
        record_audit_event(
            db,
            action="PLATFORM_ADMIN_GRANTED_VIA_CLI",
            target_type="USER",
            target_id=user.id,
        )
        db.commit()
        print(f"Granted PLATFORM_ADMIN to {email}.")


if __name__ == "__main__":
    main()
