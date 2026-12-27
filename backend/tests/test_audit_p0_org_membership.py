import concurrent.futures
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.adapters.email import EmailMessage, EmailSendResult
from app.core.deps import get_email_provider
from app.core.rate_limit import rate_limiter
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.collaboration import Notification
from app.models.enums import OrgMemberRole, OrgMemberStatus, VerificationClaimType, VerificationStatus
from app.models.organization import Organization, OrganizationMember
from app.models.user import User
from app.models.verification import VerificationClaim


class NoOpEmail:
    def send(self, message: EmailMessage) -> EmailSendResult:
        return EmailSendResult(provider="noop", message_id="noop")


@pytest.fixture(autouse=True)
def _deps():
    app.dependency_overrides[get_email_provider] = lambda: NoOpEmail()
    rate_limiter.reset()
    yield
    app.dependency_overrides.pop(get_email_provider, None)


def _reg_login(client: TestClient, role: str, name: str) -> tuple[str, uuid.UUID, dict]:
    email = f"auditc_{uuid.uuid4().hex[:10]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPassword123",
            "initial_role": role,
            "accept_terms": True,
            "accept_privacy_policy": True,
        },
    )
    assert reg.status_code == 201, reg.text
    uid = uuid.UUID(reg.json()["id"])
    with get_session_factory()() as db:
        u = db.get(User, uid)
        u.is_email_verified = True
        db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
    assert login.status_code == 200
    return email, uid, {"Authorization": f"Bearer {login.json()['access_token']}"}


def _cleanup(emails: list[str]) -> None:
    with get_session_factory()() as db:
        users = db.scalars(select(User).where(User.email.in_(emails))).all()
        if not users:
            return
        uids = [u.id for u in users]
        db.execute(delete(Notification).where(Notification.user_id.in_(uids)))
        db.execute(delete(Organization).where(Organization.created_by_user_id.in_(uids)))
        db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(uids)))
        for u in users:
            db.delete(u)
        db.commit()


def test_org_membership_role_escalation_and_revocation() -> None:
    client = TestClient(app)
    e_owner, id_owner, h_owner = _reg_login(client, "INSTITUTION", "C Owner")
    e_admin, id_admin, h_admin = _reg_login(client, "INSTITUTION", "C Admin")
    e_staff, _, h_staff = _reg_login(client, "INSTITUTION", "C Staff")
    e_other, _, h_other = _reg_login(client, "INSTITUTION", "C Candidate")
    e_exp, _, h_exp = _reg_login(client, "EXPERT", "C Expert")
    emails = [e_owner, e_admin, e_staff, e_other, e_exp]
    try:
        org = client.post(
            "/api/v1/organizations",
            headers=h_owner,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "College",
                "name": f"C College {uuid.uuid4().hex[:6]}",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        ).json()
        org_id = org["id"]
        with get_session_factory()() as db:
            db.add(
                VerificationClaim(
                    organization_id=uuid.UUID(org_id),
                    claim_type=VerificationClaimType.INSTITUTION.value,
                    status=VerificationStatus.VERIFIED.value,
                )
            )
            db.commit()

        # Owner adds Admin
        m_admin = client.post(
            f"/api/v1/organizations/{org_id}/members",
            headers=h_owner,
            json={"email": e_admin, "member_role": "ADMIN"},
        )
        assert m_admin.status_code == 201

        # Admin MUST NOT grant OWNER or ADMIN
        assert (
            client.post(
                f"/api/v1/organizations/{org_id}/members",
                headers=h_admin,
                json={"email": e_other, "member_role": "OWNER"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/organizations/{org_id}/members",
                headers=h_admin,
                json={"email": e_other, "member_role": "ADMIN"},
            ).status_code
            == 403
        )

        # Admin CAN add plain MEMBER and remove them
        m_staff = client.post(
            f"/api/v1/organizations/{org_id}/members",
            headers=h_admin,
            json={"email": e_staff, "member_role": "MEMBER"},
        )
        assert m_staff.status_code == 201
        staff_member_id = m_staff.json()["id"]

        # Admin CANNOT remove or demote OWNER
        members = client.get(f"/api/v1/organizations/{org_id}/members", headers=h_owner).json()
        owner_member_id = next(m["id"] for m in members if m["member_role"] == "OWNER")
        assert (
            client.patch(
                f"/api/v1/organizations/{org_id}/members/{owner_member_id}",
                headers=h_admin,
                json={"member_role": "MEMBER"},
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/api/v1/organizations/{org_id}/members/{owner_member_id}",
                headers=h_admin,
            ).status_code
            == 403
        )

        # Last OWNER cannot demote or remove themselves
        assert (
            client.patch(
                f"/api/v1/organizations/{org_id}/members/{owner_member_id}",
                headers=h_owner,
                json={"member_role": "ADMIN"},
            ).status_code
            == 409
        )
        assert (
            client.delete(
                f"/api/v1/organizations/{org_id}/members/{owner_member_id}",
                headers=h_owner,
            ).status_code
            == 409
        )

        # Admin removes staff member -> staff loses org access immediately
        rem_staff = client.delete(
            f"/api/v1/organizations/{org_id}/members/{staff_member_id}",
            headers=h_admin,
        )
        assert rem_staff.status_code == 200
        assert (
            client.get(f"/api/v1/organizations/{org_id}/members", headers=h_staff).status_code == 403
        )

        # Admin creates requirement, then Owner removes Admin -> application notifies Owner (not departed Admin)
        cat_id = client.get("/api/v1/categories").json()[0]["id"]
        req = client.post(
            "/api/v1/requirements",
            headers=h_admin,
            json={
                "organization_id": org_id,
                "category_id": cat_id,
                "title": "Admin Created Workshop",
                "subject": "AI",
                "description": "Workshop created by admin who then departs.",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "status": "PUBLISHED",
            },
        ).json()
        rem_admin = client.delete(
            f"/api/v1/organizations/{org_id}/members/{m_admin.json()['id']}",
            headers=h_owner,
        )
        assert rem_admin.status_code == 200

        client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "AI Speaker",
                "qualification": "PhD",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        )
        app_res = client.post(
            f"/api/v1/requirements/{req['id']}/applications",
            headers=h_exp,
            json={"proposal": "Applying after requirement creator departed."},
        )
        assert app_res.status_code == 201
        with get_session_factory()() as db:
            owner_notifs = db.scalars(
                select(Notification).where(
                    Notification.user_id == id_owner,
                    Notification.notification_type == "APPLICATION_RECEIVED",
                )
            ).all()
            admin_notifs = db.scalars(
                select(Notification).where(
                    Notification.user_id == id_admin,
                    Notification.notification_type == "APPLICATION_RECEIVED",
                )
            ).all()
        assert len(owner_notifs) == 1
        assert len(admin_notifs) == 0
    finally:
        _cleanup(emails)


def test_concurrent_owner_removals_preserve_one_owner() -> None:
    client = TestClient(app)
    e1, _, h1 = _reg_login(client, "INSTITUTION", "Owner One")
    e2, _, h2 = _reg_login(client, "INSTITUTION", "Owner Two")
    emails = [e1, e2]
    try:
        org = client.post(
            "/api/v1/organizations",
            headers=h1,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "University",
                "name": f"Race Uni {uuid.uuid4().hex[:6]}",
                "city": "Pune",
                "state": "Maharashtra",
            },
        ).json()
        org_id = org["id"]
        m2 = client.post(
            f"/api/v1/organizations/{org_id}/members",
            headers=h1,
            json={"email": e2, "member_role": "OWNER"},
        ).json()
        members = client.get(f"/api/v1/organizations/{org_id}/members", headers=h1).json()
        m1_id = next(m["id"] for m in members if m["email"] == e1)
        m2_id = m2["id"]

        def remove(headers: dict, target_member_id: str) -> int:
            c = TestClient(app)
            return c.delete(
                f"/api/v1/organizations/{org_id}/members/{target_member_id}",
                headers=headers,
            ).status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(remove, h1, m2_id)
            f2 = pool.submit(remove, h2, m1_id)
            codes = sorted([f1.result(), f2.result()])

        # Under concurrent mutual removal, one succeeds (200) and the loser is blocked
        # either by losing membership after the lock (403) or by last-owner protection (409).
        assert codes in ([200, 403], [200, 409]), f"Expected [200, 403|409], got {codes}"
        with get_session_factory()() as db:
            active_owners = db.scalars(
                select(OrganizationMember).where(
                    OrganizationMember.organization_id == uuid.UUID(org_id),
                    OrganizationMember.member_role == OrgMemberRole.OWNER.value,
                    OrganizationMember.status == OrgMemberStatus.ACTIVE.value,
                )
            ).all()
        assert len(active_owners) == 1
    finally:
        _cleanup(emails)
