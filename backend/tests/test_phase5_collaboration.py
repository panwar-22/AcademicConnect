import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.adapters.email import EmailMessage, EmailSendResult
from app.core.deps import get_email_provider
from app.core.rate_limit import rate_limiter
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.organization import Organization
from app.models.user import User
from app.models.verification import VerificationClaim


class NoOpEmail:
    def send(self, message: EmailMessage) -> EmailSendResult:
        return EmailSendResult(provider="noop", message_id="noop")


@pytest.fixture(autouse=True)
def _override():
    app.dependency_overrides[get_email_provider] = lambda: NoOpEmail()
    rate_limiter.reset()
    yield
    app.dependency_overrides.pop(get_email_provider, None)


def _reg_login(client: TestClient, role: str, name: str) -> tuple[str, str, dict]:
    email = f"p5_{uuid.uuid4().hex[:10]}@example.com"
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
    assert reg.status_code == 201
    user_id = reg.json()["id"]
    with get_session_factory()() as db:
        u = db.scalar(select(User).where(User.email == email))
        u.is_email_verified = True
        db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
    return email, user_id, {"Authorization": f"Bearer {login.json()['access_token']}"}


def _cleanup(emails: list[str]) -> None:
    with get_session_factory()() as db:
        for email in emails:
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.execute(delete(Organization).where(Organization.created_by_user_id == user.id))
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
                db.delete(user)
        db.commit()


def test_phase5_end_to_end_collaboration_and_history() -> None:
    client = TestClient(app)
    emails: list[str] = []
    try:
        e_exp, id_exp, h_exp = _reg_login(client, "EXPERT", "Indore AI Expert")
        e_org, id_org, h_org = _reg_login(client, "INSTITUTION", "Bhopal Dean")
        emails.extend([e_exp, e_org])

        cat_id = client.get("/api/v1/categories").json()[0]["id"]

        expert = client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "Generative AI Trainer",
                "qualification": "M.Tech CS",
                "city": "Indore",
                "state": "Madhya Pradesh",
                "work_mode": "OFFLINE",
                "expected_fee": 10000,
                "fee_type": "FIXED",
                "is_public": True,
            },
        ).json()

        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "University",
                "name": "Bhopal University",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        ).json()

        # Unverified org cannot invite experts
        assert (
            client.post(
                "/api/v1/invitations",
                headers=h_org,
                json={
                    "organization_id": org["id"],
                    "expert_profile_id": expert["id"],
                    "message": "Please lead our two-day AI workshop.",
                    "proposed_budget": 10000,
                },
            ).status_code
            == 403
        )

        # Verify org in DB
        with get_session_factory()() as db:
            db.add(
                VerificationClaim(
                    claim_type="INSTITUTION",
                    organization_id=uuid.UUID(org["id"]),
                    status="VERIFIED",
                    reviewed_at=datetime.now(timezone.utc),
                )
            )
            db.commit()

        req = client.post(
            "/api/v1/requirements",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "category_id": cat_id,
                "title": "Two-day AI Workshop",
                "subject": "Artificial Intelligence",
                "description": "Hands-on offline workshop covering Python and Generative AI.",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "work_mode": "OFFLINE",
                "budget_min": 10000,
                "budget_max": 10000,
                "status": "PUBLISHED",
            },
        ).json()

        # 1. Apply #1 succeeds
        app1 = client.post(
            f"/api/v1/requirements/{req['id']}/applications",
            headers=h_exp,
            json={
                "proposal": "I have conducted 15+ hands-on Generative AI workshops.",
                "proposed_fee": 10000,
                "availability_confirmed": True,
            },
        )
        assert app1.status_code == 201
        app1_id = app1.json()["id"]
        assert app1.json()["attempt_number"] == 1

        # 2. Duplicate active application blocked (409)
        dup = client.post(
            f"/api/v1/requirements/{req['id']}/applications",
            headers=h_exp,
            json={"proposal": "Trying to apply twice while active.", "proposed_fee": 9500},
        )
        assert dup.status_code == 409

        # 3. Other user cannot withdraw applicant's application
        assert (
            client.patch(
                f"/api/v1/applications/{app1_id}/status",
                headers=h_org,
                json={"status": "WITHDRAWN"},
            ).status_code
            == 403
        )

        # 4. Expert withdraws #1 -> history preserved
        wd = client.patch(
            f"/api/v1/applications/{app1_id}/status",
            headers=h_exp,
            json={"status": "WITHDRAWN"},
        )
        assert wd.status_code == 200
        assert wd.json()["status"] == "WITHDRAWN"

        # 5. Expert re-applies -> attempt_number = 2, links previous_application_id
        app2 = client.post(
            f"/api/v1/requirements/{req['id']}/applications",
            headers=h_exp,
            json={
                "proposal": "Updated proposal with lab handouts and datasets included.",
                "proposed_fee": 10000,
                "availability_confirmed": True,
            },
        )
        assert app2.status_code == 201
        app2_id = app2.json()["id"]
        assert app2.json()["attempt_number"] == 2
        assert app2.json()["previous_application_id"] == app1_id

        # Institution sees BOTH withdrawn history and active attempt
        req_apps = client.get(f"/api/v1/requirements/{req['id']}/applications", headers=h_org)
        assert req_apps.status_code == 200
        assert len(req_apps.json()) == 2

        # 5b. Manual connections before acceptance: canonical duplicate blocked, email hidden until ACCEPTED
        conn = client.post(
            "/api/v1/connections",
            headers=h_org,
            json={"recipient_user_id": id_exp, "note": "Let's coordinate workshop logistics."},
        )
        assert conn.status_code == 201
        conn_id = conn.json()["id"]
        assert conn.json()["peer_email"] is None

        # Reverse duplicate blocked
        assert (
            client.post("/api/v1/connections", headers=h_exp, json={"recipient_user_id": id_org}).status_code
            == 409
        )

        # Requester cannot self-accept
        assert (
            client.patch(
                f"/api/v1/connections/{conn_id}",
                headers=h_org,
                json={"status": "ACCEPTED"},
            ).status_code
            == 403
        )

        # 6. Org shortlists & accepts #2; illegal ACCEPTED -> REJECTED blocked
        assert (
            client.patch(
                f"/api/v1/applications/{app2_id}/status",
                headers=h_org,
                json={"status": "SHORTLISTED"},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/applications/{app2_id}/status",
                headers=h_org,
                json={"status": "ACCEPTED"},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/applications/{app2_id}/status",
                headers=h_org,
                json={"status": "REJECTED"},
            ).status_code
            == 400
        )

        # 7. Invitations flow
        inv = client.post(
            "/api/v1/invitations",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "expert_profile_id": expert["id"],
                "requirement_id": req["id"],
                "message": "We would love to invite you for our two-day AI workshop.",
                "proposed_budget": 10000,
            },
        )
        assert inv.status_code == 201
        inv_id = inv.json()["id"]
        resp_inv = client.patch(
            f"/api/v1/invitations/{inv_id}/respond",
            headers=h_exp,
            json={"status": "ACCEPTED"},
        )
        assert resp_inv.status_code == 200
        assert resp_inv.json()["status"] == "ACCEPTED"

        # 8. Accepting application/invitation automatically accepted the connection -> peer_email revealed to BOTH sides
        exp_conns = client.get("/api/v1/connections", headers=h_exp).json()
        assert len(exp_conns) == 1
        assert exp_conns[0]["status"] == "ACCEPTED"
        assert exp_conns[0]["peer_email"] == e_org

        org_conns = client.get("/api/v1/connections", headers=h_org).json()
        assert org_conns[0]["peer_email"] == e_exp

        # Duplicate manual request after auto-acceptance stays blocked
        assert (
            client.post("/api/v1/connections", headers=h_org, json={"recipient_user_id": id_exp}).status_code
            == 409
        )

        # 9. Notifications delivered & mark-all-read clears unread_count
        notifs = client.get("/api/v1/notifications", headers=h_exp).json()
        assert notifs["unread_count"] >= 2
        assert client.patch("/api/v1/notifications/read-all", headers=h_exp).status_code == 200
        assert client.get("/api/v1/notifications", headers=h_exp).json()["unread_count"] == 0
    finally:
        _cleanup(emails)
