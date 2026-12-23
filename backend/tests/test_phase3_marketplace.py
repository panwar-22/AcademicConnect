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
def _override_deps():
    app.dependency_overrides[get_email_provider] = lambda: NoOpEmail()
    rate_limiter.reset()
    yield
    app.dependency_overrides.pop(get_email_provider, None)


def _create_user_and_headers(client: TestClient, role: str) -> tuple[str, dict]:
    email = f"p3_{uuid.uuid4().hex[:10]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Dr. Vikram Patel",
            "email": email,
            "password": "StrongPassword123",
            "initial_role": role,
            "accept_terms": True,
            "accept_privacy_policy": True,
        },
    )
    assert reg.status_code == 201
    with get_session_factory()() as db:
        u = db.scalar(select(User).where(User.email == email))
        u.is_email_verified = True
        db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
    assert login.status_code == 200
    return email, {"Authorization": f"Bearer {login.json()['access_token']}"}


def _cleanup(emails: list[str]) -> None:
    with get_session_factory()() as db:
        for email in emails:
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.execute(delete(Organization).where(Organization.created_by_user_id == user.id))
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
                db.delete(user)
        db.commit()


def test_services_and_requirements_verification_gates() -> None:
    client = TestClient(app)
    emails: list[str] = []
    try:
        email_exp, h_exp = _create_user_and_headers(client, "EXPERT")
        email_org, h_org = _create_user_and_headers(client, "INSTITUTION")
        emails.extend([email_exp, email_org])

        categories = client.get("/api/v1/categories").json()
        skills = client.get("/api/v1/skills").json()
        cat_id = categories[0]["id"]
        skill_ids = [skills[0]["id"], skills[1]["id"]]

        # --- Expert service CRUD ---
        exp = client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "GenAI Workshop Instructor",
                "qualification": "M.Tech CS",
                "city": "Indore",
                "state": "Madhya Pradesh",
                "work_mode": "OFFLINE",
                "expected_fee": 10000,
                "fee_type": "PER_DAY",
                "availability_status": "AVAILABLE",
            },
        )
        assert exp.status_code == 201

        svc = client.post(
            "/api/v1/experts/me/services",
            headers=h_exp,
            json={
                "category_id": cat_id,
                "title": "Two-day Generative AI Workshop",
                "description": "Hands-on workshop covering Python, LLMs, and prompt engineering.",
                "duration_text": "2 days",
                "expected_fee": 10000,
                "fee_type": "FIXED",
                "city": "Indore",
                "state": "Madhya Pradesh",
                "work_mode": "OFFLINE",
                "skill_ids": skill_ids,
                "status": "PUBLISHED",
            },
        )
        assert svc.status_code == 201
        svc_id = svc.json()["id"]
        assert svc.json()["status"] == "PUBLISHED"
        assert len(svc.json()["skills"]) == 2

        # Other user cannot touch expert's service
        assert (
            client.patch(
                f"/api/v1/experts/me/services/{svc_id}/status",
                headers=h_org,
                json={"status": "UNPUBLISHED"},
            ).status_code
            == 403
        )

        # Toggle & soft delete
        unpub = client.patch(
            f"/api/v1/experts/me/services/{svc_id}/status",
            headers=h_exp,
            json={"status": "UNPUBLISHED"},
        )
        assert unpub.status_code == 200
        assert unpub.json()["status"] == "UNPUBLISHED"
        assert client.delete(f"/api/v1/experts/me/services/{svc_id}", headers=h_exp).status_code == 200

        # --- Institution requirements + verification publish gate ---
        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "University",
                "name": "Bhopal Tech University",
                "official_email": "secret-dean@example.edu.in",
                "phone": "+91-9999999999",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        )
        assert org.status_code == 201
        org_id = org.json()["id"]

        base_req = {
            "organization_id": org_id,
            "category_id": cat_id,
            "title": "Two-day AI & Generative AI Workshop",
            "subject": "Artificial Intelligence",
            "description": "Seeking an experienced AI instructor for a two-day offline workshop in Bhopal.",
            "min_experience_years": 3,
            "budget_min": 8000,
            "budget_max": 12000,
            "fee_type": "FIXED",
            "city": "Bhopal",
            "state": "Madhya Pradesh",
            "work_mode": "OFFLINE",
            "start_date": "2027-01-15",
            "end_date": "2027-01-16",
            "positions_count": 1,
            "skill_ids": skill_ids,
        }

        # Invalid ranges rejected
        bad_budget = {**base_req, "budget_min": 15000, "budget_max": 10000}
        assert client.post("/api/v1/requirements", headers=h_org, json=bad_budget).status_code == 422

        bad_dates = {**base_req, "start_date": "2027-01-20", "end_date": "2027-01-15"}
        assert client.post("/api/v1/requirements", headers=h_org, json=bad_dates).status_code == 422

        # Unverified institution BLOCKED from publishing directly
        blocked_pub = client.post(
            "/api/v1/requirements", headers=h_org, json={**base_req, "status": "PUBLISHED"}
        )
        assert blocked_pub.status_code == 403

        # Unverified institution ALLOWED to save DRAFT
        draft = client.post("/api/v1/requirements", headers=h_org, json={**base_req, "status": "DRAFT"})
        assert draft.status_code == 201
        req_id = draft.json()["id"]

        # Draft is NOT publicly visible
        assert client.get(f"/api/v1/requirements/{req_id}").status_code == 404

        # Unverified institution BLOCKED from transitioning DRAFT -> PUBLISHED
        assert (
            client.patch(
                f"/api/v1/requirements/{req_id}/status",
                headers=h_org,
                json={"status": "PUBLISHED"},
            ).status_code
            == 403
        )

        # Simulate admin approving INSTITUTION verification claim in DB (Phase 6 adds admin API)
        with get_session_factory()() as db:
            db.add(
                VerificationClaim(
                    claim_type="INSTITUTION",
                    organization_id=uuid.UUID(org_id),
                    status="VERIFIED",
                    reviewed_at=datetime.now(timezone.utc),
                    review_note="Verified in test.",
                )
            )
            db.commit()

        # Now publishing succeeds
        pub = client.patch(
            f"/api/v1/requirements/{req_id}/status",
            headers=h_org,
            json={"status": "PUBLISHED"},
        )
        assert pub.status_code == 200
        assert pub.json()["status"] == "PUBLISHED"
        assert pub.json()["published_at"] is not None

        # Public view works & masks private org contact fields
        pub_get = client.get(f"/api/v1/requirements/{req_id}")
        assert pub_get.status_code == 200
        assert "official_email" not in pub_get.json()
        assert "phone" not in pub_get.json()

        # Non-member cannot mutate or delete
        assert (
            client.put(
                f"/api/v1/requirements/{req_id}",
                headers=h_exp,
                json={"title": "Hijacked"},
            ).status_code
            == 403
        )

        # State machine transitions: PUBLISHED -> PAUSED -> CLOSED; CLOSED -> PUBLISHED illegal
        assert (
            client.patch(
                f"/api/v1/requirements/{req_id}/status", headers=h_org, json={"status": "PAUSED"}
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/requirements/{req_id}/status", headers=h_org, json={"status": "CLOSED"}
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/requirements/{req_id}/status", headers=h_org, json={"status": "PUBLISHED"}
            ).status_code
            == 400
        )
    finally:
        _cleanup(emails)
