import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.email import EmailProvider
from app.adapters.email_templates import render_notification_email
from app.services.email_outbox_service import dispatch_outbox_ids, enqueue_email
from app.core.config import Settings
from app.core.security import hash_ip
from app.models.collaboration import Application, Connection, Invitation, Notification
from app.models.enums import (
    ApplicationStatus,
    ConnectionStatus,
    InvitationStatus,
    OrgKind,
    OrgMemberRole,
    RequirementStatus,
    VerificationClaimType,
    VerificationStatus,
)
from app.models.expert import ExpertProfile
from app.models.marketplace import Requirement
from app.models.organization import Organization
from app.models.user import User
from app.models.verification import VerificationClaim
from app.schemas.collaboration import (
    ApplicationCreateRequest,
    ApplicationResponse,
    ConnectionCreateRequest,
    ConnectionResponse,
    InvitationCreateRequest,
    InvitationResponse,
    NotificationListResponse,
    NotificationResponse,
)
from app.services.audit_service import record_audit_event
from app.services.organization_service import (
    get_active_membership,
    require_org_role,
    resolve_org_notification_recipient,
)

ACTIVE_APP_STATUSES = {
    ApplicationStatus.PENDING.value,
    ApplicationStatus.VIEWED.value,
    ApplicationStatus.SHORTLISTED.value,
    ApplicationStatus.ACCEPTED.value,
}

ORG_APP_TRANSITIONS: dict[str, set[str]] = {
    ApplicationStatus.PENDING.value: {
        ApplicationStatus.VIEWED.value,
        ApplicationStatus.SHORTLISTED.value,
        ApplicationStatus.ACCEPTED.value,
        ApplicationStatus.REJECTED.value,
    },
    ApplicationStatus.VIEWED.value: {
        ApplicationStatus.SHORTLISTED.value,
        ApplicationStatus.ACCEPTED.value,
        ApplicationStatus.REJECTED.value,
    },
    ApplicationStatus.SHORTLISTED.value: {
        ApplicationStatus.ACCEPTED.value,
        ApplicationStatus.REJECTED.value,
    },
}

EXPERT_WITHDRAWABLE = {
    ApplicationStatus.PENDING.value,
    ApplicationStatus.VIEWED.value,
    ApplicationStatus.SHORTLISTED.value,
}


def _notify(
    db: Session,
    *,
    user_id: uuid.UUID,
    notification_type: str,
    title: str,
    body: str,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    email_provider: EmailProvider | None = None,
) -> uuid.UUID | None:
    db.add(
        Notification(
            user_id=user_id,
            notification_type=notification_type,
            title=title,
            body=body,
            entity_type=entity_type,
            entity_id=entity_id,
        )
    )
    if email_provider is not None:
        recipient = db.get(User, user_id)
        if recipient is not None and recipient.email:
            subject, text_body, html_body = render_notification_email(title, body)
            outbox = enqueue_email(
                db,
                to=recipient.email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
                template_name=notification_type.lower()[:64],
            )
            return outbox.id
    return None


def _serialize_application(db: Session, app_row: Application) -> ApplicationResponse:
    req = db.get(Requirement, app_row.requirement_id)
    org = db.get(Organization, req.organization_id) if req else None
    exp = db.get(ExpertProfile, app_row.expert_profile_id)
    exp_user = db.get(User, exp.user_id) if exp else None
    return ApplicationResponse(
        id=app_row.id,
        requirement_id=app_row.requirement_id,
        requirement_title=req.title if req else "",
        organization_name=org.name if org else "",
        expert_profile_id=app_row.expert_profile_id,
        expert_slug=exp.slug if exp else "",
        expert_name=exp_user.full_name if exp_user else "",
        attempt_number=app_row.attempt_number,
        previous_application_id=app_row.previous_application_id,
        proposal=app_row.proposal,
        proposed_fee=app_row.proposed_fee,
        availability_confirmed=app_row.availability_confirmed,
        status=app_row.status,
        status_changed_at=app_row.status_changed_at,
        withdrawn_at=app_row.withdrawn_at,
        created_at=app_row.created_at,
        updated_at=app_row.updated_at,
    )


def _serialize_invitation(db: Session, inv: Invitation) -> InvitationResponse:
    org = db.get(Organization, inv.organization_id)
    exp = db.get(ExpertProfile, inv.expert_profile_id)
    exp_user = db.get(User, exp.user_id) if exp else None
    req = db.get(Requirement, inv.requirement_id) if inv.requirement_id else None
    return InvitationResponse(
        id=inv.id,
        organization_id=inv.organization_id,
        organization_name=org.name if org else "",
        expert_profile_id=inv.expert_profile_id,
        expert_slug=exp.slug if exp else "",
        expert_name=exp_user.full_name if exp_user else "",
        requirement_id=inv.requirement_id,
        requirement_title=req.title if req else None,
        message=inv.message,
        proposed_budget=inv.proposed_budget,
        proposed_start_date=inv.proposed_start_date,
        proposed_end_date=inv.proposed_end_date,
        status=inv.status,
        responded_at=inv.responded_at,
        created_at=inv.created_at,
    )


def _serialize_connection(db: Session, conn: Connection, viewer_id: uuid.UUID) -> ConnectionResponse:
    is_requester = conn.requester_user_id == viewer_id
    peer_id = conn.recipient_user_id if is_requester else conn.requester_user_id
    peer = db.get(User, peer_id)
    reveal_contact = conn.status == ConnectionStatus.ACCEPTED.value
    return ConnectionResponse(
        id=conn.id,
        requester_user_id=conn.requester_user_id,
        recipient_user_id=conn.recipient_user_id,
        peer_user_id=peer_id,
        peer_name=peer.full_name if peer else "",
        peer_email=peer.email if (peer and reveal_contact) else None,
        status=conn.status,
        note=conn.note,
        direction="SENT" if is_requester else "RECEIVED",
        responded_at=conn.responded_at,
        created_at=conn.created_at,
    )


# ---- Applications (history-preserving) ----


def apply_to_requirement(
    db: Session,
    *,
    requirement_id: uuid.UUID,
    user: User,
    payload: ApplicationCreateRequest,
    settings: Settings,
    email_provider: EmailProvider,
    client_ip: str | None,
    request_id: str | None,
) -> ApplicationResponse:
    expert = db.scalar(
        select(ExpertProfile).where(
            ExpertProfile.user_id == user.id,
            ExpertProfile.deleted_at.is_(None),
        )
    )
    if expert is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Create your expert profile before applying.",
        )

    req = db.scalar(
        select(Requirement).where(
            Requirement.id == requirement_id,
            Requirement.deleted_at.is_(None),
            Requirement.status == RequirementStatus.PUBLISHED.value,
        )
    )
    if req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Published requirement not found.",
        )

    org = db.scalar(
        select(Organization).where(
            Organization.id == req.organization_id,
            Organization.deleted_at.is_(None),
        )
    )
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Published requirement not found.",
        )
    verified_org_claim = db.scalar(
        select(VerificationClaim.id).where(
            VerificationClaim.organization_id == org.id,
            VerificationClaim.claim_type == org.org_kind,
            VerificationClaim.status == VerificationStatus.VERIFIED.value,
        )
    )
    if verified_org_claim is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This organization is not currently verified to accept applications.",
        )

    today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    if req.application_deadline is not None and req.application_deadline < today_ist:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Applications for this requirement have closed.",
        )

    if get_active_membership(db, req.organization_id, user.id) is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot apply to your own organization's requirement.",
        )

    # Check active application and preserve full prior attempt history.
    active = db.scalar(
        select(Application).where(
            Application.requirement_id == req.id,
            Application.expert_profile_id == expert.id,
            Application.status.in_(ACTIVE_APP_STATUSES),
            Application.deleted_at.is_(None),
        )
    )
    if active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have an active application for this requirement.",
        )

    latest_prior = db.scalar(
        select(Application)
        .where(
            Application.requirement_id == req.id,
            Application.expert_profile_id == expert.id,
            Application.deleted_at.is_(None),
        )
        .order_by(Application.attempt_number.desc(), Application.created_at.desc())
    )

    now = datetime.now(timezone.utc)
    application = Application(
        requirement_id=req.id,
        expert_profile_id=expert.id,
        attempt_number=(latest_prior.attempt_number + 1) if latest_prior else 1,
        previous_application_id=latest_prior.id if latest_prior else None,
        proposal=payload.proposal.strip(),
        proposed_fee=payload.proposed_fee,
        availability_confirmed=payload.availability_confirmed,
        status=ApplicationStatus.PENDING.value,
        status_changed_at=now,
    )
    db.add(application)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You already have an active application for this requirement.",
        )

    outbox_id = _notify(
        db,
        user_id=resolve_org_notification_recipient(db, req.organization_id, req.created_by_user_id),
        notification_type="APPLICATION_RECEIVED",
        title="New application received",
        body=f"{user.full_name} applied to '{req.title}' (attempt #{application.attempt_number}).",
        entity_type="APPLICATION",
        entity_id=application.id,
        email_provider=email_provider,
    )
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="APPLICATION_SUBMITTED",
        target_type="APPLICATION",
        target_id=application.id,
        metadata={"requirement_id": str(req.id), "attempt_number": application.attempt_number},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    if outbox_id:
        dispatch_outbox_ids(db, [outbox_id], email_provider)
    db.refresh(application)
    return _serialize_application(db, application)


def list_my_applications(db: Session, user: User) -> list[ApplicationResponse]:
    expert = db.scalar(
        select(ExpertProfile).where(ExpertProfile.user_id == user.id, ExpertProfile.deleted_at.is_(None))
    )
    if expert is None:
        return []
    rows = db.scalars(
        select(Application)
        .where(Application.expert_profile_id == expert.id, Application.deleted_at.is_(None))
        .order_by(Application.created_at.desc())
    ).all()
    return [_serialize_application(db, r) for r in rows]


def list_requirement_applications(
    db: Session, *, requirement_id: uuid.UUID, user: User
) -> list[ApplicationResponse]:
    req = db.scalar(
        select(Requirement).where(Requirement.id == requirement_id, Requirement.deleted_at.is_(None))
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found.")
    require_org_role(
        db,
        req.organization_id,
        user,
        {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value, OrgMemberRole.MEMBER.value},
    )
    rows = db.scalars(
        select(Application)
        .where(Application.requirement_id == req.id, Application.deleted_at.is_(None))
        .order_by(Application.created_at.desc())
    ).all()
    return [_serialize_application(db, r) for r in rows]


def ensure_connection(
    db: Session, expert_user_id: uuid.UUID, org_user_id: uuid.UUID
) -> None:
    """Create or accept a peer Connection inside the caller's transaction."""
    if expert_user_id == org_user_id:
        return
    a, b = Connection.requester_user_id, Connection.recipient_user_id
    pair_filter = or_(
        and_(a == expert_user_id, b == org_user_id),
        and_(a == org_user_id, b == expert_user_id),
    )
    conn = db.scalar(select(Connection).where(pair_filter).with_for_update())
    if conn is None:
        try:
            with db.begin_nested():
                conn = Connection(
                    requester_user_id=expert_user_id,
                    recipient_user_id=org_user_id,
                    status=ConnectionStatus.ACCEPTED.value,
                    responded_at=datetime.now(timezone.utc),
                )
                db.add(conn)
                db.flush()
            return
        except IntegrityError:
            conn = db.scalar(select(Connection).where(pair_filter).with_for_update())
            if conn is None:
                return
    conn.status = ConnectionStatus.ACCEPTED.value
    conn.responded_at = datetime.now(timezone.utc)


def update_application_status(
    db: Session,
    *,
    application_id: uuid.UUID,
    user: User,
    new_status: ApplicationStatus,
    settings: Settings,
    email_provider: EmailProvider,
    client_ip: str | None,
    request_id: str | None,
) -> ApplicationResponse:
    app_row = db.scalar(
        select(Application)
        .where(Application.id == application_id, Application.deleted_at.is_(None))
        .with_for_update()
    )
    if app_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found.")

    expert = db.get(ExpertProfile, app_row.expert_profile_id)
    req = db.get(Requirement, app_row.requirement_id)
    if expert is None or req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Related record missing.")

    now = datetime.now(timezone.utc)
    if new_status == ApplicationStatus.WITHDRAWN:
        if expert.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the applicant can withdraw this application.",
            )
        if app_row.status not in EXPERT_WITHDRAWABLE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot withdraw application from status {app_row.status}.",
            )
        app_row.status = ApplicationStatus.WITHDRAWN.value
        app_row.withdrawn_at = now
        notify_target = resolve_org_notification_recipient(
            db, req.organization_id, req.created_by_user_id
        )
        notif_title = "Application withdrawn"
        notif_body = f"{user.full_name} withdrew their application for '{req.title}'."
    else:
        require_org_role(
            db,
            req.organization_id,
            user,
            {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
        )
        allowed = ORG_APP_TRANSITIONS.get(app_row.status, set())
        if new_status.value not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot transition application from {app_row.status} to {new_status.value}.",
            )
        app_row.status = new_status.value
        if new_status == ApplicationStatus.ACCEPTED:
            actor_membership = get_active_membership(db, req.organization_id, user.id)
            org_contact_id = (
                user.id
                if actor_membership is not None
                else resolve_org_notification_recipient(
                    db, req.organization_id, req.created_by_user_id
                )
            )
            ensure_connection(db, expert.user_id, org_contact_id)
        notify_target = expert.user_id
        notif_title = f"Application {new_status.value.lower()}"
        notif_body = f"Your application for '{req.title}' is now {new_status.value}."

    app_row.status_changed_at = now
    outbox_id = _notify(
        db,
        user_id=notify_target,
        notification_type="APPLICATION_STATUS_UPDATED",
        title=notif_title,
        body=notif_body,
        entity_type="APPLICATION",
        entity_id=app_row.id,
        email_provider=email_provider,
    )
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="APPLICATION_STATUS_CHANGED",
        target_type="APPLICATION",
        target_id=app_row.id,
        metadata={"to": app_row.status},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    if outbox_id:
        dispatch_outbox_ids(db, [outbox_id], email_provider)
    db.refresh(app_row)
    return _serialize_application(db, app_row)


# ---- Invitations ----


def send_invitation(
    db: Session,
    *,
    user: User,
    payload: InvitationCreateRequest,
    settings: Settings,
    email_provider: EmailProvider,
    client_ip: str | None,
    request_id: str | None,
) -> InvitationResponse:
    org = require_org_role(
        db,
        payload.organization_id,
        user,
        {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value},
    )
    required_claim = (
        VerificationClaimType.INSTITUTION.value
        if org.org_kind == OrgKind.INSTITUTION.value
        else VerificationClaimType.COMMUNITY.value
    )
    verified = db.scalar(
        select(VerificationClaim.id).where(
            VerificationClaim.organization_id == org.id,
            VerificationClaim.claim_type == required_claim,
            VerificationClaim.status == VerificationStatus.VERIFIED.value,
        )
    )
    if verified is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Organization must have a VERIFIED {required_claim} claim before inviting experts.",
        )

    expert = db.scalar(
        select(ExpertProfile).where(
            ExpertProfile.id == payload.expert_profile_id,
            ExpertProfile.deleted_at.is_(None),
            ExpertProfile.is_public.is_(True),
        )
    )
    if expert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Expert not found.")
    if expert.user_id == user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot invite yourself.")

    if payload.requirement_id is not None:
        req = db.scalar(
            select(Requirement).where(
                Requirement.id == payload.requirement_id,
                Requirement.organization_id == org.id,
                Requirement.deleted_at.is_(None),
            )
        )
        if req is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid requirement.")

    inv = Invitation(
        organization_id=org.id,
        sent_by_user_id=user.id,
        expert_profile_id=expert.id,
        requirement_id=payload.requirement_id,
        message=payload.message.strip(),
        proposed_budget=payload.proposed_budget,
        proposed_start_date=payload.proposed_start_date,
        proposed_end_date=payload.proposed_end_date,
        status=InvitationStatus.PENDING.value,
    )
    db.add(inv)
    db.flush()

    outbox_id = _notify(
        db,
        user_id=expert.user_id,
        notification_type="INVITATION_RECEIVED",
        title="New institutional invitation",
        body=f"{org.name} invited you to collaborate on AcademicConnect.",
        entity_type="INVITATION",
        entity_id=inv.id,
        email_provider=email_provider,
    )
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="INVITATION_SENT",
        target_type="INVITATION",
        target_id=inv.id,
        metadata={"organization_id": str(org.id), "expert_profile_id": str(expert.id)},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    if outbox_id:
        dispatch_outbox_ids(db, [outbox_id], email_provider)
    db.refresh(inv)
    return _serialize_invitation(db, inv)


def list_my_invitations(db: Session, user: User) -> list[InvitationResponse]:
    expert = db.scalar(
        select(ExpertProfile).where(ExpertProfile.user_id == user.id, ExpertProfile.deleted_at.is_(None))
    )
    if expert is None:
        return []
    rows = db.scalars(
        select(Invitation)
        .where(Invitation.expert_profile_id == expert.id, Invitation.deleted_at.is_(None))
        .order_by(Invitation.created_at.desc())
    ).all()
    return [_serialize_invitation(db, r) for r in rows]


def list_org_invitations(
    db: Session, *, organization_id: uuid.UUID, user: User
) -> list[InvitationResponse]:
    require_org_role(
        db,
        organization_id,
        user,
        {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value, OrgMemberRole.MEMBER.value},
    )
    rows = db.scalars(
        select(Invitation)
        .where(Invitation.organization_id == organization_id, Invitation.deleted_at.is_(None))
        .order_by(Invitation.created_at.desc())
    ).all()
    return [_serialize_invitation(db, r) for r in rows]


def respond_invitation(
    db: Session,
    *,
    invitation_id: uuid.UUID,
    user: User,
    new_status: InvitationStatus,
    settings: Settings,
    email_provider: EmailProvider,
    client_ip: str | None,
    request_id: str | None,
) -> InvitationResponse:
    inv = db.scalar(
        select(Invitation)
        .where(Invitation.id == invitation_id, Invitation.deleted_at.is_(None))
        .with_for_update()
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found.")
    if inv.status != InvitationStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invitation is already {inv.status}.",
        )

    expert = db.get(ExpertProfile, inv.expert_profile_id)
    org = db.get(Organization, inv.organization_id)
    if expert is None or org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Related record missing.")

    if new_status == InvitationStatus.WITHDRAWN:
        require_org_role(
            db, inv.organization_id, user, {OrgMemberRole.OWNER.value, OrgMemberRole.ADMIN.value}
        )
        notify_target = expert.user_id
        title = "Invitation withdrawn"
        body = f"{org.name} withdrew their invitation."
    elif new_status in (InvitationStatus.ACCEPTED, InvitationStatus.DECLINED):
        if expert.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the invited expert can accept or decline.",
            )
        notify_target = resolve_org_notification_recipient(
            db, inv.organization_id, inv.sent_by_user_id
        )
        if new_status == InvitationStatus.ACCEPTED:
            ensure_connection(db, expert.user_id, notify_target)
        title = f"Invitation {new_status.value.lower()}"
        body = f"{user.full_name} {new_status.value.lower()} your invitation."
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status.")

    inv.status = new_status.value
    inv.responded_at = datetime.now(timezone.utc)
    outbox_id = _notify(
        db,
        user_id=notify_target,
        notification_type="INVITATION_STATUS_UPDATED",
        title=title,
        body=body,
        entity_type="INVITATION",
        entity_id=inv.id,
        email_provider=email_provider,
    )
    record_audit_event(
        db,
        actor_user_id=user.id,
        action="INVITATION_RESPONDED",
        target_type="INVITATION",
        target_id=inv.id,
        metadata={"to": inv.status},
        ip_hash=hash_ip(client_ip, settings.jwt_secret_key),
        request_id=request_id,
    )
    db.commit()
    if outbox_id:
        dispatch_outbox_ids(db, [outbox_id], email_provider)
    db.refresh(inv)
    return _serialize_invitation(db, inv)


# ---- Connections (consent-gated contact reveal) ----


def request_connection(
    db: Session,
    *,
    user: User,
    payload: ConnectionCreateRequest,
    email_provider: EmailProvider,
) -> ConnectionResponse:
    if payload.recipient_user_id == user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot connect with yourself.")

    recipient = db.scalar(
        select(User).where(
            User.id == payload.recipient_user_id,
            User.deleted_at.is_(None),
            User.is_active.is_(True),
        )
    )
    if recipient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    existing = db.scalar(
        select(Connection).where(
            or_(
                (Connection.requester_user_id == user.id)
                & (Connection.recipient_user_id == recipient.id),
                (Connection.requester_user_id == recipient.id)
                & (Connection.recipient_user_id == user.id),
            )
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A connection request already exists between these users.",
        )

    conn = Connection(
        requester_user_id=user.id,
        recipient_user_id=recipient.id,
        note=payload.note.strip() if payload.note else None,
        status=ConnectionStatus.PENDING.value,
    )
    db.add(conn)
    db.flush()

    outbox_id = _notify(
        db,
        user_id=recipient.id,
        notification_type="CONNECTION_REQUESTED",
        title="New connection request",
        body=f"{user.full_name} wants to connect with you on AcademicConnect.",
        entity_type="CONNECTION",
        entity_id=conn.id,
        email_provider=email_provider,
    )
    db.commit()
    if outbox_id:
        dispatch_outbox_ids(db, [outbox_id], email_provider)
    db.refresh(conn)
    return _serialize_connection(db, conn, user.id)


def list_connections(db: Session, user: User) -> list[ConnectionResponse]:
    rows = db.scalars(
        select(Connection)
        .where(
            or_(
                Connection.requester_user_id == user.id,
                Connection.recipient_user_id == user.id,
            )
        )
        .order_by(Connection.created_at.desc())
    ).all()
    return [_serialize_connection(db, r, user.id) for r in rows]


def respond_connection(
    db: Session,
    *,
    connection_id: uuid.UUID,
    user: User,
    new_status: ConnectionStatus,
    email_provider: EmailProvider,
) -> ConnectionResponse:
    conn = db.get(Connection, connection_id)
    if conn is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Connection not found.")
    if conn.recipient_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the recipient can respond to this request.",
        )
    if conn.status != ConnectionStatus.PENDING.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Request already handled.")
    if new_status not in (ConnectionStatus.ACCEPTED, ConnectionStatus.REJECTED):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid status.")

    conn.status = new_status.value
    conn.responded_at = datetime.now(timezone.utc)
    outbox_id = _notify(
        db,
        user_id=conn.requester_user_id,
        notification_type="CONNECTION_UPDATED",
        title=f"Connection request {new_status.value.lower()}",
        body=f"{user.full_name} {new_status.value.lower()} your connection request.",
        entity_type="CONNECTION",
        entity_id=conn.id,
        email_provider=email_provider,
    )
    db.commit()
    if outbox_id:
        dispatch_outbox_ids(db, [outbox_id], email_provider)
    db.refresh(conn)
    return _serialize_connection(db, conn, user.id)


# ---- Notifications ----


def list_notifications(db: Session, user: User) -> NotificationListResponse:
    rows = db.scalars(
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
    ).all()
    unread = int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user.id,
                Notification.is_read.is_(False),
            )
        )
        or 0
    )
    return NotificationListResponse(
        items=[NotificationResponse.model_validate(r) for r in rows],
        unread_count=unread,
    )


def mark_notification_read(db: Session, *, notification_id: uuid.UUID, user: User) -> NotificationResponse:
    row = db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")
    if not row.is_read:
        row.is_read = True
        row.read_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(row)
    return NotificationResponse.model_validate(row)


def mark_all_notifications_read(db: Session, user: User) -> None:
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=datetime.now(timezone.utc))
    )
    db.commit()
