import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.deps import get_client_ip, get_current_user, get_request_id
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.organization import (
    OrganizationCreateRequest,
    OrganizationMemberAddRequest,
    OrganizationMemberResponse,
    OrganizationMemberUpdateRequest,
    OrganizationPrivateResponse,
    OrganizationPublicResponse,
    OrganizationUpdateRequest,
)
from app.services import organization_service

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.post("", response_model=OrganizationPrivateResponse, status_code=status.HTTP_201_CREATED)
def create_org(
    payload: OrganizationCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrganizationPrivateResponse:
    return organization_service.create_organization(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@router.get("/me", response_model=list[OrganizationPrivateResponse])
def list_my_orgs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrganizationPrivateResponse]:
    return organization_service.list_my_organizations(db, current_user)


@router.put("/{org_id}", response_model=OrganizationPrivateResponse)
def update_org(
    org_id: uuid.UUID,
    payload: OrganizationUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrganizationPrivateResponse:
    return organization_service.update_organization(
        db,
        org_id=org_id,
        user=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@router.get("/{org_id}/members", response_model=list[OrganizationMemberResponse])
def list_members(
    org_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrganizationMemberResponse]:
    return organization_service.list_organization_members(db, org_id=org_id, user=current_user)


@router.post("/{org_id}/members", response_model=OrganizationMemberResponse, status_code=status.HTTP_201_CREATED)
def add_member(
    org_id: uuid.UUID,
    payload: OrganizationMemberAddRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrganizationMemberResponse:
    return organization_service.add_organization_member(
        db,
        org_id=org_id,
        actor=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@router.patch("/{org_id}/members/{member_id}", response_model=OrganizationMemberResponse)
def update_member(
    org_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: OrganizationMemberUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrganizationMemberResponse:
    return organization_service.update_organization_member(
        db,
        org_id=org_id,
        member_id=member_id,
        actor=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@router.delete("/{org_id}/members/{member_id}", response_model=MessageResponse)
def remove_member(
    org_id: uuid.UUID,
    member_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    organization_service.remove_organization_member(
        db,
        org_id=org_id,
        member_id=member_id,
        actor=current_user,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return MessageResponse(message="Member removed from organization.")


@router.get("/{identifier}", response_model=OrganizationPublicResponse)
def get_public_org(
    identifier: str,
    db: Session = Depends(get_db),
) -> OrganizationPublicResponse:
    return organization_service.get_organization_public(db, identifier)
