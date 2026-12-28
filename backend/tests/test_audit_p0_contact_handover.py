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
from app.models.collaboration import Connection, Notification
from app.models.enums import VerificationClaimType, VerificationStatus
from app.models.organization import Organization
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
    email = f"auditd_{uuid.uuid4().hex[:10]}@example.com"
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
        db.execute(
            delete(Connection).where(
                Connection.requester_user_id.in_(uids) | Connection.recipient_user_id.in_(uids)
            )
        )
        db.execute(delete(Notification).where(Notification.user_id.in_(uids)))
        db.execute(delete(Organization).where(Organization.created_by_user_id.in_(uids)))
        db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(uids)))
        for u in users:
            db.delete(u)
        db.commit()


def test_contact_handover_on_application_accept_and_privacy_on_reject() -> None:
    client = TestClient(app)
    e_org, _, h_org = _reg_login(client, "INSTITUTION", "D Org Owner")
    e_exp, _, h_exp = _reg_login(client, "EXPERT", "D Expert")
    e_exp2, _, h_exp2 = _reg_login(client, "EXPERT", "D Rejected Expert")
    e_third, _, h_third = _reg_login(client, "EXPERT", "D Outsider")
    emails = [e_org, e_exp, e_exp2, e_third]
    try:
        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "College",
                "name": f"D College {uuid.uuid4().hex[:6]}",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        ).json()
        with get_session_factory()() as db:
            db.add(
                VerificationClaim(
                    organization_id=uuid.UUID(org["id"]),
                    claim_type=VerificationClaimType.INSTITUTION.value,
                    status=VerificationStatus.VERIFIED.value,
                )
            )
            db.commit()
        for h in (h_exp, h_exp2):
            client.post(
                "/api/v1/experts/profile",
                headers=h,
                json={
                    "headline": "GenAI Trainer",
                    "qualification": "M.Tech",
                    "city": "Indore",
                    "state": "Madhya Pradesh",
                },
            )
        cat_id = client.get("/api/v1/categories").json()[0]["id"]
        req = client.post(
            "/api/v1/requirements",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "category_id": cat_id,
                "title": "Handover Workshop",
                "subject": "AI",
                "description": "Two day workshop needing contact handover.",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "status": "PUBLISHED",
            },
        ).json()

        app1 = client.post(
            f"/api/v1/requirements/{req['id']}/applications",
            headers=h_exp,
            json={"proposal": "Happy to run this workshop in Bhopal."},
        ).json()
        app2 = client.post(
            f"/api/v1/requirements/{req['id']}/applications",
            headers=h_exp2,
            json={"proposal": "Second expert proposal for workshop."},
        ).json()

        # Before acceptance: zero connections / no emails exposed
        assert client.get("/api/v1/connections", headers=h_exp).json() == []
        assert client.get("/api/v1/connections", headers=h_org).json() == []

        # Reject app2 -> still no connection for exp2
        assert (
            client.patch(
                f"/api/v1/applications/{app2['id']}/status",
                headers=h_org,
                json={"status": "REJECTED"},
            ).status_code
            == 200
        )
        assert client.get("/api/v1/connections", headers=h_exp2).json() == []

        # Accept app1 -> both sides immediately see each other's email
        assert (
            client.patch(
                f"/api/v1/applications/{app1['id']}/status",
                headers=h_org,
                json={"status": "ACCEPTED"},
            ).status_code
            == 200
        )
        exp_conns = client.get("/api/v1/connections", headers=h_exp).json()
        org_conns = client.get("/api/v1/connections", headers=h_org).json()
        assert len(exp_conns) == 1
        assert exp_conns[0]["status"] == "ACCEPTED"
        assert exp_conns[0]["peer_email"] == e_org
        assert len(org_conns) == 1
        assert org_conns[0]["status"] == "ACCEPTED"
        assert org_conns[0]["peer_email"] == e_exp

        # Unrelated outsider sees nothing
        assert client.get("/api/v1/connections", headers=h_third).json() == []
    finally:
        _cleanup(emails)


def test_contact_handover_on_invitation_and_existing_pending_connection() -> None:
    client = TestClient(app)
    e_owner, id_owner, h_owner = _reg_login(client, "INSTITUTION", "Inv Owner")
    e_sender, _, h_sender = _reg_login(client, "INSTITUTION", "Inv Departing Admin")
    e_exp, _, h_exp = _reg_login(client, "EXPERT", "Inv Expert")
    emails = [e_owner, e_sender, e_exp]
    try:
        org = client.post(
            "/api/v1/organizations",
            headers=h_owner,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "University",
                "name": f"D Uni {uuid.uuid4().hex[:6]}",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        ).json()
        with get_session_factory()() as db:
            db.add(
                VerificationClaim(
                    organization_id=uuid.UUID(org["id"]),
                    claim_type=VerificationClaimType.INSTITUTION.value,
                    status=VerificationStatus.VERIFIED.value,
                )
            )
            db.commit()
        m_sender = client.post(
            f"/api/v1/organizations/{org['id']}/members",
            headers=h_owner,
            json={"email": e_sender, "member_role": "ADMIN"},
        ).json()
        exp = client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "Cloud Architect",
                "qualification": "B.Tech",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        ).json()

        # Pre-existing PENDING connection between owner and expert should upgrade cleanly
        pending_conn = client.post(
            "/api/v1/connections",
            headers=h_exp,
            json={"recipient_user_id": str(id_owner), "note": "Say hi"},
        )
        assert pending_conn.status_code == 201
        assert pending_conn.json()["peer_email"] is None

        inv = client.post(
            "/api/v1/invitations",
            headers=h_sender,
            json={
                "organization_id": org["id"],
                "expert_profile_id": exp["id"],
                "message": "Guest lecture on cloud systems.",
            },
        ).json()
        # Sender departs before expert accepts -> handover goes to active OWNER
        assert (
            client.delete(
                f"/api/v1/organizations/{org['id']}/members/{m_sender['id']}",
                headers=h_owner,
            ).status_code
            == 200
        )

        acc = client.patch(
            f"/api/v1/invitations/{inv['id']}/respond",
            headers=h_exp,
            json={"status": "ACCEPTED"},
        )
        assert acc.status_code == 200

        exp_conns = client.get("/api/v1/connections", headers=h_exp).json()
        assert len(exp_conns) == 1
        assert exp_conns[0]["status"] == "ACCEPTED"
        assert exp_conns[0]["peer_email"] == e_owner
        assert client.get("/api/v1/connections", headers=h_sender).json() == []
    finally:
        _cleanup(emails)


def test_concurrent_accept_vs_withdraw_never_leaks_contact_on_withdrawn() -> None:
    client = TestClient(app)
    e_org, _, h_org = _reg_login(client, "INSTITUTION", "Race Org")
    e_exp, _, h_exp = _reg_login(client, "EXPERT", "Race Expert")
    emails = [e_org, e_exp]
    try:
        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "College",
                "name": f"Race D College {uuid.uuid4().hex[:6]}",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        ).json()
        with get_session_factory()() as db:
            db.add(
                VerificationClaim(
                    organization_id=uuid.UUID(org["id"]),
                    claim_type=VerificationClaimType.INSTITUTION.value,
                    status=VerificationStatus.VERIFIED.value,
                )
            )
            db.commit()
        client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "Security Trainer",
                "qualification": "M.Tech",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        )
        cat_id = client.get("/api/v1/categories").json()[0]["id"]
        req = client.post(
            "/api/v1/requirements",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "category_id": cat_id,
                "title": "Race Workshop",
                "subject": "Security",
                "description": "Concurrency check for accept vs withdraw.",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "status": "PUBLISHED",
            },
        ).json()
        app_row = client.post(
            f"/api/v1/requirements/{req['id']}/applications",
            headers=h_exp,
            json={"proposal": "Testing concurrent accept and withdraw race."},
        ).json()

        def act(headers: dict, new_status: str) -> int:
            c = TestClient(app)
            return c.patch(
                f"/api/v1/applications/{app_row['id']}/status",
                headers=headers,
                json={"status": new_status},
            ).status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f_acc = pool.submit(act, h_org, "ACCEPTED")
            f_wdr = pool.submit(act, h_exp, "WITHDRAWN")
            codes = sorted([f_acc.result(), f_wdr.result()])

        assert codes == [200, 400], f"Expected [200, 400], got {codes}"
        my_app = client.get("/api/v1/experts/me/applications", headers=h_exp).json()[0]
        conns = client.get("/api/v1/connections", headers=h_exp).json()
        if my_app["status"] == "WITHDRAWN":
            assert conns == []
        else:
            assert my_app["status"] == "ACCEPTED"
            assert len(conns) == 1 and conns[0]["peer_email"] == e_org
    finally:
        _cleanup(emails)
