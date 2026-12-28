import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.adapters.email import EmailProvider
from app.adapters.email_templates import (
    render_email_verification,
    render_password_reset,
)
from app.services.email_outbox_service import dispatch_outbox_ids, enqueue_email
from app.core.config import Settings
from app.core.deps import get_active_roles
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_ip,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.auth import AuthToken, UserConsent
from app.models.enums import ConsentType, TokenType, VerificationClaimType, VerificationStatus
from app.models.user import User, UserRoleGrant
from app.models.verification import VerificationClaim
from app.schemas.auth import (
    ActivateCapabilityRequest,
    AuthTokenResponse,
    RegisterRequest,
    ResetPasswordRequest,
    UserMeResponse,
    VerificationClaimSummary,
)
from app.services.audit_service import record_audit_event

# Pre-computed dummy hash to keep login timing consistent when user does not exist.
_DUMMY_PASSWORD_HASH = hash_password("AcademicConnectDummyTimingGuard!2026")


def build_user_me(db: Session, user: User) -> UserMeResponse:
    roles = get_active_roles(db, user.id)
    claims = list(
        db.scalars(
            select(VerificationClaim)
            .where(VerificationClaim.subject_user_id == user.id)
            .order_by(VerificationClaim.claim_type)
        ).all()
    )
    return UserMeResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_email_verified=user.is_email_verified,
        roles=roles,
        verification_claims=[VerificationClaimSummary.model_validate(c) for c in claims],
        created_at=user.created_at,
    )


def _issue_session_tokens(
    db: Session,
    *,
    user: User,
    settings: Settings,
    family_id: uuid.UUID | None = None,
    user_agent: str | None = None,
    ip_hash_value: str | None = None,
) -> tuple[AuthTokenResponse, str]:
    roles = get_active_roles(db, user.id)
    access_token, expires_in = create_access_token(user.id, roles, settings)

    raw_refresh = generate_opaque_token()
    now = datetime.now(timezone.utc)
    refresh_row = AuthToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        token_type=TokenType.REFRESH.value,
        family_id=family_id or uuid.uuid4(),
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        user_agent=user_agent[:255] if user_agent else None,
        ip_hash=ip_hash_value,
    )
    db.add(refresh_row)
    db.flush()

    response = AuthTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=build_user_me(db, user),
    )
    return response, raw_refresh


def _create_and_enqueue_email_verification(
    db: Session,
    *,
    user: User,
    settings: Settings,
    ip_hash_value: str | None,
) -> uuid.UUID:
    now = datetime.now(timezone.utc)
    # Invalidate prior unconsumed verification tokens.
    db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.token_type == TokenType.EMAIL_VERIFY.value,
            AuthToken.consumed_at.is_(None),
            AuthToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    raw_token = generate_opaque_token()
    db.add(
        AuthToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            token_type=TokenType.EMAIL_VERIFY.value,
            expires_at=now + timedelta(hours=settings.email_verify_expire_hours),
            ip_hash=ip_hash_value,
        )
    )
    verify_url = f"{settings.frontend_base_url.rstrip('/')}/verify-email?token={raw_token}"
    subject, text_body, html_body = render_email_verification(
        user.full_name, verify_url, settings.email_verify_expire_hours
    )
    outbox = enqueue_email(
        db,
        to=user.email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        template_name="email_verification",
        max_attempts=settings.email_outbox_max_attempts,
    )
    return outbox.id


def register_user(
    db: Session,
    *,
    payload: RegisterRequest,
    settings: Settings,
    email_provider: EmailProvider,
    client_ip: str | None,
    request_id: str | None,
) -> UserMeResponse:
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    ip_digest = hash_ip(client_ip, settings.jwt_secret_key)
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        is_active=True,
        is_email_verified=False,
    )
    db.add(user)
    db.flush()

    db.add(UserRoleGrant(user_id=user.id, role=payload.initial_role.value))

    now = datetime.now(timezone.utc)
    db.add(
        UserConsent(
            user_id=user.id,
            consent_type=ConsentType.TERMS.value,
            policy_version=settings.policy_version,
            accepted_at=now,
            ip_hash=ip_digest,
        )
    )
    db.add(
        UserConsent(
            user_id=user.id,
            consent_type=ConsentType.PRIVACY_POLICY.value,
            policy_version=settings.policy_version,
            accepted_at=now,
            ip_hash=ip_digest,
        )
    )

    db.add(
        VerificationClaim(
            claim_type=VerificationClaimType.EMAIL.value,
            subject_user_id=user.id,
            status=VerificationStatus.PENDING.value,
            submitted_at=now,
        )
    )

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="USER_REGISTERED",
        target_type="USER",
        target_id=user.id,
        metadata={"initial_role": payload.initial_role.value, "policy_version": settings.policy_version},
        ip_hash=ip_digest,
        request_id=request_id,
    )

    outbox_id = _create_and_enqueue_email_verification(
        db,
        user=user,
        settings=settings,
        ip_hash_value=ip_digest,
    )

    db.commit()
    # Dispatch AFTER commit so external email outages never roll back registration.
    dispatch_outbox_ids(db, [outbox_id], email_provider)
    db.refresh(user)
    return build_user_me(db, user)


def login_user(
    db: Session,
    *,
    email: str,
    password: str,
    settings: Settings,
    user_agent: str | None,
    client_ip: str | None,
    request_id: str | None,
) -> tuple[AuthTokenResponse, str]:
    user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    ip_digest = hash_ip(client_ip, settings.jwt_secret_key)

    if user is None:
        verify_password(password, _DUMMY_PASSWORD_HASH)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not verify_password(password, user.password_hash):
        record_audit_event(
            db,
            actor_user_id=user.id,
            action="LOGIN_FAILED",
            target_type="USER",
            target_id=user.id,
            ip_hash=ip_digest,
            request_id=request_id,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")
    if user.suspended_at is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is suspended.")

    user.last_login_at = datetime.now(timezone.utc)
    token_response, raw_refresh = _issue_session_tokens(
        db,
        user=user,
        settings=settings,
        user_agent=user_agent,
        ip_hash_value=ip_digest,
    )
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="USER_LOGGED_IN",
        target_type="USER",
        target_id=user.id,
        ip_hash=ip_digest,
        request_id=request_id,
    )
    db.commit()
    return token_response, raw_refresh


def refresh_session(
    db: Session,
    *,
    raw_refresh_token: str | None,
    settings: Settings,
    user_agent: str | None,
    client_ip: str | None,
    request_id: str | None,
) -> tuple[AuthTokenResponse, str]:
    if not raw_refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token missing.")

    now = datetime.now(timezone.utc)
    ip_digest = hash_ip(client_ip, settings.jwt_secret_key)
    token_row = db.scalar(
        select(AuthToken)
        .where(
            AuthToken.token_hash == hash_token(raw_refresh_token),
            AuthToken.token_type == TokenType.REFRESH.value,
        )
        .with_for_update()
    )
    if token_row is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    # Concurrent multi-tab refresh grace window: treat immediate replay as a harmless race
    # without revoking the session family or issuing a second token.
    if (
        token_row.consumed_at is not None
        and token_row.revoked_at is None
        and now - token_row.consumed_at < timedelta(seconds=10)
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Refresh already in progress.",
        )

    # Reuse detection: if a rotated/revoked token is presented again, revoke its entire family.
    if token_row.revoked_at is not None or token_row.consumed_at is not None:
        if token_row.family_id is not None:
            db.execute(
                update(AuthToken)
                .where(
                    AuthToken.family_id == token_row.family_id,
                    AuthToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            record_audit_event(
                db,
                actor_user_id=token_row.user_id,
                action="REFRESH_TOKEN_REUSE_DETECTED",
                target_type="USER",
                target_id=token_row.user_id,
                ip_hash=ip_digest,
                request_id=request_id,
            )
            db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session invalidated for security reasons. Please sign in again.",
        )

    if token_row.expires_at <= now:
        token_row.revoked_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired.")

    user = db.get(User, token_row.user_id)
    if user is None or user.deleted_at is not None or not user.is_active or user.suspended_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is unavailable.")

    token_row.consumed_at = now
    token_response, new_raw_refresh = _issue_session_tokens(
        db,
        user=user,
        settings=settings,
        family_id=token_row.family_id,
        user_agent=user_agent,
        ip_hash_value=ip_digest,
    )
    db.commit()
    return token_response, new_raw_refresh


def logout_user(
    db: Session,
    *,
    raw_refresh_token: str | None,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> None:
    if not raw_refresh_token:
        return
    now = datetime.now(timezone.utc)
    token_row = db.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(raw_refresh_token),
            AuthToken.token_type == TokenType.REFRESH.value,
        )
    )
    if token_row is None:
        return

    if token_row.family_id is not None:
        db.execute(
            update(AuthToken)
            .where(AuthToken.family_id == token_row.family_id, AuthToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    else:
        token_row.revoked_at = now

    record_audit_event(
        db,
        actor_user_id=token_row.user_id,
        action="USER_LOGGED_OUT",
        target_type="USER",
        target_id=token_row.user_id,
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()


def verify_email_token(
    db: Session,
    *,
    raw_token: str,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> None:
    now = datetime.now(timezone.utc)
    token_row = db.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(raw_token),
            AuthToken.token_type == TokenType.EMAIL_VERIFY.value,
        )
    )
    if (
        token_row is None
        or token_row.consumed_at is not None
        or token_row.revoked_at is not None
        or token_row.expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification link is invalid or has expired.",
        )

    user = db.get(User, token_row.user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    token_row.consumed_at = now
    user.is_email_verified = True
    user.email_verified_at = now

    claim = db.scalar(
        select(VerificationClaim).where(
            VerificationClaim.subject_user_id == user.id,
            VerificationClaim.claim_type == VerificationClaimType.EMAIL.value,
        )
    )
    if claim is None:
        db.add(
            VerificationClaim(
                claim_type=VerificationClaimType.EMAIL.value,
                subject_user_id=user.id,
                status=VerificationStatus.VERIFIED.value,
                submitted_at=now,
                reviewed_at=now,
                review_note="Verified via single-use email token.",
            )
        )
    else:
        claim.status = VerificationStatus.VERIFIED.value
        claim.reviewed_at = now
        claim.review_note = "Verified via single-use email token."

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="EMAIL_VERIFIED",
        target_type="USER",
        target_id=user.id,
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()


def resend_verification_email(
    db: Session,
    *,
    email: str,
    settings: Settings,
    email_provider: EmailProvider,
    client_ip: str | None,
) -> None:
    user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    if user is None or user.is_email_verified or not user.is_active:
        return
    outbox_id = _create_and_enqueue_email_verification(
        db,
        user=user,
        settings=settings,
        ip_hash_value=hash_ip(client_ip, settings.jwt_secret_key),
    )
    db.commit()
    dispatch_outbox_ids(db, [outbox_id], email_provider)


def request_password_reset(
    db: Session,
    *,
    email: str,
    settings: Settings,
    email_provider: EmailProvider,
    client_ip: str | None,
    request_id: str | None,
) -> None:
    user = db.scalar(select(User).where(User.email == email, User.deleted_at.is_(None)))
    if user is None or not user.is_active:
        return

    now = datetime.now(timezone.utc)
    ip_digest = hash_ip(client_ip, settings.jwt_secret_key)

    db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.token_type == TokenType.PASSWORD_RESET.value,
            AuthToken.consumed_at.is_(None),
            AuthToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    raw_token = generate_opaque_token()
    db.add(
        AuthToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            token_type=TokenType.PASSWORD_RESET.value,
            expires_at=now + timedelta(minutes=settings.password_reset_expire_minutes),
            ip_hash=ip_digest,
        )
    )
    reset_url = f"{settings.frontend_base_url.rstrip('/')}/reset-password?token={raw_token}"
    subject, text_body, html_body = render_password_reset(
        user.full_name, reset_url, settings.password_reset_expire_minutes
    )
    outbox = enqueue_email(
        db,
        to=user.email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        template_name="password_reset",
        max_attempts=settings.email_outbox_max_attempts,
    )
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="PASSWORD_RESET_REQUESTED",
        target_type="USER",
        target_id=user.id,
        ip_hash=ip_digest,
        request_id=request_id,
    )
    db.commit()
    dispatch_outbox_ids(db, [outbox.id], email_provider)


def reset_password(
    db: Session,
    *,
    payload: ResetPasswordRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> None:
    now = datetime.now(timezone.utc)
    token_row = db.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(payload.token),
            AuthToken.token_type == TokenType.PASSWORD_RESET.value,
        )
    )
    if (
        token_row is None
        or token_row.consumed_at is not None
        or token_row.revoked_at is not None
        or token_row.expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset link is invalid or has expired.",
        )

    user = db.get(User, token_row.user_id)
    if user is None or user.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found.")

    user.password_hash = hash_password(payload.new_password)
    token_row.consumed_at = now

    # Revoke all active refresh sessions so stolen sessions are killed immediately.
    db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.token_type == TokenType.REFRESH.value,
            AuthToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="PASSWORD_RESET_COMPLETED",
        target_type="USER",
        target_id=user.id,
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()


def activate_capability(
    db: Session,
    *,
    user: User,
    payload: ActivateCapabilityRequest,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> UserMeResponse:
    existing = db.scalar(
        select(UserRoleGrant).where(
            UserRoleGrant.user_id == user.id,
            UserRoleGrant.role == payload.role.value,
            UserRoleGrant.revoked_at.is_(None),
        )
    )
    if existing is None:
        db.add(UserRoleGrant(user_id=user.id, role=payload.role.value, granted_by=user.id))
        record_audit_event(
            db,
            actor_user_id=user.id,
            action="CAPABILITY_ACTIVATED",
            target_type="USER",
            target_id=user.id,
            metadata={"role": payload.role.value},
            ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
            request_id=request_id,
        )
        db.commit()
    return build_user_me(db, user)


def request_account_deletion(
    db: Session,
    *,
    user: User,
    current_password: str,
    settings: Settings,
    client_ip: str | None,
    request_id: str | None,
) -> None:
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )

    now = datetime.now(timezone.utc)
    user.deletion_requested_at = now
    user.is_active = False

    # Immediately revoke all active sessions and tokens for this user.
    db.execute(
        update(AuthToken)
        .where(AuthToken.user_id == user.id, AuthToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )

    record_audit_event(
        db,
        actor_user_id=user.id,
        action="ACCOUNT_DELETION_REQUESTED",
        target_type="USER",
        target_id=user.id,
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
