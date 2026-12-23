import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.adapters.email import EmailProvider
from app.core.config import Settings, get_settings
from app.core.deps import (
    get_client_ip,
    get_current_user,
    get_email_provider,
    get_request_id,
    require_verified_email,
)
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.collaboration import (
    ApplicationCreateRequest,
    ApplicationResponse,
    ApplicationStatusUpdateRequest,
    ConnectionCreateRequest,
    ConnectionRespondRequest,
    ConnectionResponse,
    InvitationCreateRequest,
    InvitationRespondRequest,
    InvitationResponse,
    NotificationListResponse,
    NotificationResponse,
)
from app.services import collaboration_service

router = APIRouter(tags=["Collaboration"])


# ---- Applications ----


@router.post(
    "/requirements/{requirement_id}/applications",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
def apply_to_requirement(
    requirement_id: uuid.UUID,
    payload: ApplicationCreateRequest,
    request: Request,
    current_user: User = Depends(require_verified_email),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> ApplicationResponse:
    return collaboration_service.apply_to_requirement(
        db,
        requirement_id=requirement_id,
        user=current_user,
        payload=payload,
        settings=settings,
        email_provider=email_provider,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@router.get("/experts/me/applications", response_model=list[ApplicationResponse])
def my_applications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationResponse]:
    return collaboration_service.list_my_applications(db, current_user)


@router.get("/requirements/{requirement_id}/applications", response_model=list[ApplicationResponse])
def requirement_applications(
    requirement_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationResponse]:
    return collaboration_service.list_requirement_applications(
        db, requirement_id=requirement_id, user=current_user
    )


@router.patch("/applications/{application_id}/status", response_model=ApplicationResponse)
def update_application_status(
    application_id: uuid.UUID,
    payload: ApplicationStatusUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> ApplicationResponse:
    return collaboration_service.update_application_status(
        db,
        application_id=application_id,
        user=current_user,
        new_status=payload.status,
        settings=settings,
        email_provider=email_provider,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


# ---- Invitations ----


@router.post("/invitations", response_model=InvitationResponse, status_code=status.HTTP_201_CREATED)
def send_invitation(
    payload: InvitationCreateRequest,
    request: Request,
    current_user: User = Depends(require_verified_email),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> InvitationResponse:
    return collaboration_service.send_invitation(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        email_provider=email_provider,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@router.get("/experts/me/invitations", response_model=list[InvitationResponse])
def my_invitations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InvitationResponse]:
    return collaboration_service.list_my_invitations(db, current_user)


@router.get("/organizations/{org_id}/invitations", response_model=list[InvitationResponse])
def org_invitations(
    org_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InvitationResponse]:
    return collaboration_service.list_org_invitations(db, organization_id=org_id, user=current_user)


@router.patch("/invitations/{invitation_id}/respond", response_model=InvitationResponse)
def respond_invitation(
    invitation_id: uuid.UUID,
    payload: InvitationRespondRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> InvitationResponse:
    return collaboration_service.respond_invitation(
        db,
        invitation_id=invitation_id,
        user=current_user,
        new_status=payload.status,
        settings=settings,
        email_provider=email_provider,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


# ---- Connections ----


@router.post("/connections", response_model=ConnectionResponse, status_code=status.HTTP_201_CREATED)
def request_connection(
    payload: ConnectionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> ConnectionResponse:
    return collaboration_service.request_connection(
        db, user=current_user, payload=payload, email_provider=email_provider
    )


@router.get("/connections", response_model=list[ConnectionResponse])
def list_connections(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConnectionResponse]:
    return collaboration_service.list_connections(db, current_user)


@router.patch("/connections/{connection_id}", response_model=ConnectionResponse)
def respond_connection(
    connection_id: uuid.UUID,
    payload: ConnectionRespondRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> ConnectionResponse:
    return collaboration_service.respond_connection(
        db,
        connection_id=connection_id,
        user=current_user,
        new_status=payload.status,
        email_provider=email_provider,
    )


# ---- Notifications ----


@router.get("/notifications", response_model=NotificationListResponse)
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    return collaboration_service.list_notifications(db, current_user)


@router.patch("/notifications/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    return collaboration_service.mark_notification_read(
        db, notification_id=notification_id, user=current_user
    )


@router.patch("/notifications/read-all", response_model=MessageResponse)
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    collaboration_service.mark_all_notifications_read(db, current_user)
    return MessageResponse(message="All notifications marked as read.")
