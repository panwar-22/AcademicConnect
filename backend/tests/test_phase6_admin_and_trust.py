import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.adapters.email import EmailMessage, EmailSendResult
from app.adapters.storage import LocalPrivateStorageProvider
from app.core.deps import get_email_provider, get_storage_provider
from app.core.rate_limit import rate_limiter
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.enums import UserRole
from app.models.organization import Organization
from app.models.trust import Review
from app.models.user import User, UserRoleGrant

VALID_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"


class NoOpEmail:
    def send(self, message: EmailMessage) -> EmailSendResult:
        return EmailSendResult(provider="noop", message_id="noop")


@pytest.fixture()
def _deps(tmp_path: Path):
    storage = LocalPrivateStorageProvider(str(tmp_path / "private"))
    app.dependency_overrides[get_email_provider] = lambda: NoOpEmail()
    app.dependency_overrides[get_storage_provider] = lambda: storage
    rate_limiter.reset()
    yield
    app.dependency_overrides.pop(get_email_provider, None)
    app.dependency_overrides.pop(get_storage_provider, None)


def _reg_login(client: TestClient, role: str, name: str, make_admin: bool = False) -> tuple[str, str, dict, str]:
    email = f"p6_{uuid.uuid4().hex[:10]}@example.com"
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

    if make_admin:
        with get_session_factory()() as db:
            db.add(UserRoleGrant(user_id=uuid.UUID(user_id), role=UserRole.PLATFORM_ADMIN.value))
            db.commit()

    with get_session_factory()() as db:
        u = db.scalar(select(User).where(User.email == email))
        u.is_email_verified = True
        db.commit()

    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
    assert login.status_code == 200
    csrf = client.cookies.get("ac_csrf_token") or ""
    return email, user_id, {"Authorization": f"Bearer {login.json()['access_token']}"}, csrf


def _cleanup(emails: list[str]) -> None:
    with get_session_factory()() as db:
        for email in emails:
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.execute(delete(Review).where(Review.reviewer_user_id == user.id))
                db.execute(delete(Organization).where(Organization.created_by_user_id == user.id))
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
                db.delete(user)
        db.commit()


def test_phase6_admin_rbac_verification_suspension_and_reviews(_deps) -> None:
    client = TestClient(app)
    org_client = TestClient(app)
    emails: list[str] = []
    try:
        e_admin, id_admin, h_admin, _ = _reg_login(client, "EXPERT", "Platform Admin", make_admin=True)
        e_org, id_org, h_org, csrf_org = _reg_login(org_client, "INSTITUTION", "College Admin")
        e_exp, _, h_exp, _ = _reg_login(client, "EXPERT", "Indore Trainer")
        emails.extend([e_admin, e_org, e_exp])

        # 1. Non-admin BLOCKED from all admin endpoints
        for path in (
            "/api/v1/admin/dashboard",
            "/api/v1/admin/users",
            "/api/v1/admin/verifications",
            "/api/v1/admin/reports",
            "/api/v1/admin/audit-logs",
        ):
            assert client.get(path, headers=h_exp).status_code == 403

        # 2. Institution uploads doc & submits INSTITUTION claim -> starts PENDING
        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "College",
                "name": "Indore Engineering College",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        ).json()
        doc = client.post(
            "/api/v1/documents",
            headers=h_org,
            data={"purpose": "INSTITUTION_REG", "organization_id": org["id"]},
            files={"file": ("aicte.pdf", VALID_PDF, "application/pdf")},
        ).json()
        claim = client.post(
            "/api/v1/verifications/claims",
            headers=h_org,
            json={
                "claim_type": "INSTITUTION",
                "organization_id": org["id"],
                "document_ids": [doc["id"]],
            },
        ).json()
        assert claim["status"] == "PENDING"

        cat_id = client.get("/api/v1/categories").json()[0]["id"]
        # Draft succeeds, direct publish fails before admin approval
        req = client.post(
            "/api/v1/requirements",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "category_id": cat_id,
                "title": "AI Workshop Draft",
                "subject": "AI",
                "description": "Draft workshop before admin verification approval.",
                "city": "Indore",
                "state": "Madhya Pradesh",
                "status": "DRAFT",
            },
        ).json()
        assert (
            client.patch(
                f"/api/v1/requirements/{req['id']}/status",
                headers=h_org,
                json={"status": "PUBLISHED"},
            ).status_code
            == 403
        )

        # 3. Admin approves claim -> publishing immediately unlocked!
        approved = client.patch(
            f"/api/v1/admin/verifications/{claim['id']}",
            headers=h_admin,
            json={"status": "VERIFIED", "review_note": "AICTE certificate verified."},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "VERIFIED"

        pub = client.patch(
            f"/api/v1/requirements/{req['id']}/status",
            headers=h_org,
            json={"status": "PUBLISHED"},
        )
        assert pub.status_code == 200

        # 4. Admin moderates requirement (PAUSE)
        mod = client.patch(
            f"/api/v1/admin/requirements/{req['id']}/moderate",
            headers=h_admin,
            json={"action": "PAUSE", "note": "Reviewing budget clarity."},
        )
        assert mod.status_code == 200
        assert mod.json()["status"] == "PAUSED"

        # Re-publish so expert can apply for review test
        client.patch(
            f"/api/v1/requirements/{req['id']}/status",
            headers=h_org,
            json={"status": "PUBLISHED"},
        )

        # 5. Reviews blocked before ACCEPTED, allowed after ACCEPTED
        exp = client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "AI Specialist",
                "qualification": "PhD",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        ).json()
        app_row = client.post(
            f"/api/v1/requirements/{req['id']}/applications",
            headers=h_exp,
            json={"proposal": "Happy to run this two-day AI workshop."},
        ).json()

        assert (
            client.post(
                "/api/v1/reviews",
                headers=h_org,
                json={
                    "expert_profile_id": exp["id"],
                    "application_id": app_row["id"],
                    "rating": 5,
                    "comment": "Too early",
                },
            ).status_code
            == 403
        )
        client.patch(
            f"/api/v1/applications/{app_row['id']}/status",
            headers=h_org,
            json={"status": "ACCEPTED"},
        )
        rev = client.post(
            "/api/v1/reviews",
            headers=h_org,
            json={
                "expert_profile_id": exp["id"],
                "application_id": app_row["id"],
                "rating": 5,
                "comment": "Excellent instructor!",
            },
        )
        assert rev.status_code == 201
        assert len(client.get(f"/api/v1/experts/{exp['id']}/reviews").json()) == 1

        # 6. Reports submission & admin resolution
        rep = client.post(
            "/api/v1/reports",
            headers=h_exp,
            json={
                "target_type": "REQUIREMENT",
                "target_id": req["id"],
                "reason": "Clarify travel allowance",
            },
        )
        assert rep.status_code == 201
        resolved = client.patch(
            f"/api/v1/admin/reports/{rep.json()['id']}",
            headers=h_admin,
            json={"status": "RESOLVED", "resolution_note": "Clarified with institution."},
        )
        assert resolved.status_code == 200
        assert resolved.json()["status"] == "RESOLVED"

        # 7. Admin cannot self-suspend
        assert (
            client.patch(
                f"/api/v1/admin/users/{id_admin}/status",
                headers=h_admin,
                json={"action": "SUSPEND"},
            ).status_code
            == 400
        )

        # 8. Admin suspends org user -> blocks /auth/me (403) & revokes refresh
        susp = client.patch(
            f"/api/v1/admin/users/{id_org}/status",
            headers=h_admin,
            json={"action": "SUSPEND", "reason": "Policy review"},
        )
        assert susp.status_code == 200
        assert client.get("/api/v1/auth/me", headers=h_org).status_code == 403
        assert (
            org_client.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf_org},
            ).status_code
            == 401
        )

        # 9. Admin dashboard KPIs & audit logs work
        metrics = client.get("/api/v1/admin/dashboard", headers=h_admin)
        assert metrics.status_code == 200
        assert metrics.json()["total_users"] >= 3
        logs = client.get("/api/v1/admin/audit-logs", headers=h_admin)
        assert logs.status_code == 200
        actions = {item["action"] for item in logs.json()}
        assert {
            "VERIFICATION_CLAIM_REVIEWED",
            "REQUIREMENT_MODERATED",
            "REPORT_UPDATED",
            "USER_SUSPENDED",
        }.issubset(actions)
    finally:
        _cleanup(emails)
