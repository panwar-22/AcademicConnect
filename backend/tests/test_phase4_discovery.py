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


def _register_login(client: TestClient, role: str, name: str) -> tuple[str, dict]:
    email = f"p4_{uuid.uuid4().hex[:10]}@example.com"
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "full_name": name,
                "email": email,
                "password": "StrongPassword123",
                "initial_role": role,
                "accept_terms": True,
                "accept_privacy_policy": True,
            },
        ).status_code
        == 201
    )
    with get_session_factory()() as db:
        u = db.scalar(select(User).where(User.email == email))
        u.is_email_verified = True
        db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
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


def test_discovery_fts_combined_filters_and_privacy() -> None:
    client = TestClient(app)
    tag = uuid.uuid4().hex[:6]
    emails: list[str] = []
    try:
        e_ai, h_ai = _register_login(client, "EXPERT", f"IndoreAI{tag}")
        e_priv, h_priv = _register_login(client, "EXPERT", f"HiddenExpert{tag}")
        e_org, h_org = _register_login(client, "INSTITUTION", f"BhopalDean{tag}")
        emails.extend([e_ai, e_priv, e_org])

        categories = client.get("/api/v1/categories").json()
        skills = client.get("/api/v1/skills").json()
        ai_skill = next(s for s in skills if "artificial" in s["slug"])
        cat_id = categories[0]["id"]

        # Public AI expert in Indore
        ai_exp = client.post(
            "/api/v1/experts/profile",
            headers=h_ai,
            json={
                "headline": f"Generative AI Workshop Trainer {tag}",
                "bio": "Conducts Python and Machine Learning workshops across Madhya Pradesh.",
                "qualification": "M.Tech Computer Science",
                "years_experience": 3,
                "city": "Indore",
                "state": "Madhya Pradesh",
                "work_mode": "OFFLINE",
                "expected_fee": 10000,
                "fee_type": "FIXED",
                "availability_status": "AVAILABLE",
                "is_public": True,
            },
        )
        assert ai_exp.status_code == 201
        client.put("/api/v1/experts/me/skills", headers=h_ai, json={"skill_ids": [ai_skill["id"]]})
        client.post(
            "/api/v1/experts/me/services",
            headers=h_ai,
            json={
                "category_id": cat_id,
                "title": f"AI Bootcamp {tag}",
                "description": "Two-day hands-on Generative AI workshop for engineering colleges.",
                "work_mode": "OFFLINE",
                "expected_fee": 10000,
                "fee_type": "FIXED",
                "status": "PUBLISHED",
            },
        )

        # Private expert must NEVER appear in search results
        client.post(
            "/api/v1/experts/profile",
            headers=h_priv,
            json={
                "headline": f"Private AI Trainer {tag}",
                "qualification": "PhD",
                "city": "Indore",
                "state": "Madhya Pradesh",
                "work_mode": "OFFLINE",
                "expected_fee": 10000,
                "is_public": False,
            },
        )

        # Combined expert search (FTS + skill + category + city + fee + mode)
        res = client.get(
            "/api/v1/experts",
            params={
                "q": f"Generative {tag}",
                "skill_id": ai_skill["id"],
                "category_id": cat_id,
                "city": "Indore",
                "state": "Madhya Pradesh",
                "max_fee": 12000,
                "min_experience": 2,
                "work_mode": "OFFLINE",
                "sort": "relevance",
                "page": 1,
                "page_size": 10,
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 1
        assert body["items"][0]["city"] == "Indore"
        assert "email" not in body["items"][0]
        assert "pin_code" not in body["items"][0]

        # Pagination limit validation
        assert client.get("/api/v1/experts", params={"page_size": 100}).status_code == 422

        # Verified institution publishes AI requirement in Bhopal; draft must stay excluded
        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "University",
                "name": f"Bhopal University {tag}",
                "official_email": "private@example.edu.in",
                "phone": "+91-9000000000",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        ).json()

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

        client.post(
            "/api/v1/requirements",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "category_id": cat_id,
                "title": f"Draft AI Workshop {tag}",
                "subject": "Artificial Intelligence",
                "description": "Draft requirement that must never appear publicly.",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "work_mode": "OFFLINE",
                "status": "DRAFT",
            },
        )
        pub = client.post(
            "/api/v1/requirements",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "category_id": cat_id,
                "title": f"Two-day Generative AI Workshop {tag}",
                "subject": "Artificial Intelligence",
                "description": "Looking for an AI instructor in Bhopal for a two-day offline workshop.",
                "min_experience_years": 2,
                "budget_min": 8000,
                "budget_max": 12000,
                "fee_type": "FIXED",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "work_mode": "OFFLINE",
                "start_date": "2027-02-10",
                "end_date": "2027-02-11",
                "skill_ids": [ai_skill["id"]],
                "status": "PUBLISHED",
            },
        )
        assert pub.status_code == 201

        req_search = client.get(
            "/api/v1/requirements",
            params={
                "q": f"Generative {tag}",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "min_budget": 10000,
                "max_budget": 15000,
                "skill_id": ai_skill["id"],
                "work_mode": "OFFLINE",
                "start_after": "2027-02-01",
                "sort": "relevance",
            },
        )
        assert req_search.status_code == 200
        req_body = req_search.json()
        assert req_body["total"] == 1
        assert req_body["items"][0]["city"] == "Bhopal"
        assert "official_email" not in req_body["items"][0]
        assert "phone" not in req_body["items"][0]
    finally:
        _cleanup(emails)
