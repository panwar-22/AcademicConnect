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
from app.models.organization import Organization
from app.models.user import User

VALID_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
FAKE_PDF_HTML = b"<!DOCTYPE html><html><script>alert(1)</script></html>"


class NoOpEmail:
    def send(self, message: EmailMessage) -> EmailSendResult:
        return EmailSendResult(provider="noop", message_id="noop")


@pytest.fixture()
def storage_dir(tmp_path: Path):
    provider = LocalPrivateStorageProvider(str(tmp_path / "private"))
    app.dependency_overrides[get_storage_provider] = lambda: provider
    app.dependency_overrides[get_email_provider] = lambda: NoOpEmail()
    rate_limiter.reset()
    yield provider
    app.dependency_overrides.pop(get_storage_provider, None)
    app.dependency_overrides.pop(get_email_provider, None)


def _create_and_login(client: TestClient, role: str = "EXPERT") -> tuple[str, str, dict]:
    email = f"p2_{uuid.uuid4().hex[:10]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Prof. Ananya Verma",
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
    token = login.json()["access_token"]
    return email, token, {"Authorization": f"Bearer {token}"}


def _cleanup_emails(emails: list[str]) -> None:
    with get_session_factory()() as db:
        for email in emails:
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.execute(delete(Organization).where(Organization.created_by_user_id == user.id))
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
                db.delete(user)
        db.commit()


def test_phase2_profiles_privacy_idor_and_malicious_uploads(storage_dir: LocalPrivateStorageProvider) -> None:
    client = TestClient(app)
    created_emails: list[str] = []
    try:
        email_a, _, headers_a = _create_and_login(client, role="EXPERT")
        email_b, _, headers_b = _create_and_login(client, role="INSTITUTION")
        created_emails.extend([email_a, email_b])

        # 1. Seeded taxonomy is readable
        skills = client.get("/api/v1/skills")
        assert skills.status_code == 200
        assert len(skills.json()) >= 10
        skill_ids = [skills.json()[0]["id"], skills.json()[1]["id"]]

        # 2. User A creates Expert Profile + skills
        exp = client.post(
            "/api/v1/experts/profile",
            headers=headers_a,
            json={
                "headline": "AI & Generative AI Trainer",
                "bio": "3+ years conducting hands-on college workshops across MP.",
                "qualification": "M.Tech Computer Science",
                "current_organization": "Indore AI Labs",
                "years_experience": 3,
                "areas_of_expertise": ["Generative AI", "Python"],
                "city": "Indore",
                "state": "Madhya Pradesh",
                "pin_code": "452001",
                "work_mode": "OFFLINE",
                "expected_fee": 10000,
                "fee_type": "PER_DAY",
                "availability_status": "AVAILABLE",
                "linkedin_url": "https://linkedin.com/in/example",
                "portfolio_urls": ["https://example.com"],
                "is_public": True,
            },
        )
        assert exp.status_code == 201
        expert_id = exp.json()["id"]
        expert_slug = exp.json()["slug"]
        assert exp.json()["email"] == email_a
        assert exp.json()["pin_code"] == "452001"

        upd_skills = client.put("/api/v1/experts/me/skills", headers=headers_a, json={"skill_ids": skill_ids})
        assert upd_skills.status_code == 200
        assert len(upd_skills.json()["skills"]) == 2

        # Public view MUST mask private contact fields
        pub_exp = client.get(f"/api/v1/experts/{expert_slug}")
        assert pub_exp.status_code == 200
        pub_body = pub_exp.json()
        assert "email" not in pub_body
        assert "pin_code" not in pub_body
        assert "cv_document_id" not in pub_body
        assert "user_id" not in pub_body

        # 3. Malicious upload tests
        empty_up = client.post(
            "/api/v1/documents",
            headers=headers_a,
            data={"purpose": "CV", "expert_profile_id": expert_id},
            files={"file": ("cv.pdf", b"", "application/pdf")},
        )
        assert empty_up.status_code == 400

        bad_ext = client.post(
            "/api/v1/documents",
            headers=headers_a,
            data={"purpose": "CV", "expert_profile_id": expert_id},
            files={"file": ("payload.exe", b"MZ\x90\x00", "application/octet-stream")},
        )
        assert bad_ext.status_code == 400

        spoofed = client.post(
            "/api/v1/documents",
            headers=headers_a,
            data={"purpose": "CV", "expert_profile_id": expert_id},
            files={"file": ("fake.pdf", FAKE_PDF_HTML, "application/pdf")},
        )
        assert spoofed.status_code == 400

        # 4. Valid private PDF upload succeeds & never exposes storage_key
        good_up = client.post(
            "/api/v1/documents",
            headers=headers_a,
            data={"purpose": "DEGREE", "expert_profile_id": expert_id},
            files={"file": ("../../My Degree!.pdf", VALID_PDF, "application/pdf")},
        )
        assert good_up.status_code == 201
        doc = good_up.json()
        doc_id = doc["id"]
        assert "storage_key" not in doc
        assert ".." not in doc["original_filename"]
        assert doc["mime_type"] == "application/pdf"

        # 5. Cross-user IDOR protections
        idor_upload = client.post(
            "/api/v1/documents",
            headers=headers_b,
            data={"purpose": "CV", "expert_profile_id": expert_id},
            files={"file": ("cv.pdf", VALID_PDF, "application/pdf")},
        )
        assert idor_upload.status_code == 403

        idor_download = client.get(f"/api/v1/documents/{doc_id}/download", headers=headers_b)
        assert idor_download.status_code == 403

        owner_download = client.get(f"/api/v1/documents/{doc_id}/download", headers=headers_a)
        assert owner_download.status_code == 200
        assert owner_download.content == VALID_PDF
        assert owner_download.headers["X-Content-Type-Options"] == "nosniff"
        assert "no-store" in owner_download.headers["Cache-Control"]

        # 6. Verification claim stays PENDING — NEVER auto-verified on upload/submission
        claim_res = client.post(
            "/api/v1/verifications/claims",
            headers=headers_a,
            json={
                "claim_type": "QUALIFICATION",
                "expert_profile_id": expert_id,
                "document_ids": [doc_id],
                "evidence_note": "M.Tech degree certificate",
            },
        )
        assert claim_res.status_code == 201
        assert claim_res.json()["status"] == "PENDING"

        # User B cannot steal User A's document for a claim
        steal_doc = client.post(
            "/api/v1/verifications/claims",
            headers=headers_b,
            json={
                "claim_type": "QUALIFICATION",
                "expert_profile_id": expert_id,
                "document_ids": [doc_id],
            },
        )
        assert steal_doc.status_code == 403

        # 7. Organization creation, contact masking & org-role enforcement
        org = client.post(
            "/api/v1/organizations",
            headers=headers_b,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "University",
                "name": "Bhopal Institute of Technology",
                "description": "Engineering & AI university in Bhopal.",
                "website": "https://example.edu.in",
                "official_email": "dean@example.edu.in",
                "phone": "+91-9876543210",
                "address": "123 Academic Road, Bhopal",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "pin_code": "462001",
                "contact_person_name": "Dr. Rajesh Kulkarni",
                "contact_designation": "Dean",
                "is_public": True,
            },
        )
        assert org.status_code == 201
        org_id = org.json()["id"]
        assert org.json()["my_member_role"] == "OWNER"

        pub_org = client.get(f"/api/v1/organizations/{org_id}")
        assert pub_org.status_code == 200
        assert "official_email" not in pub_org.json()
        assert "phone" not in pub_org.json()
        assert "address" not in pub_org.json()
        assert "contact_person_name" not in pub_org.json()

        # Non-member cannot update organization
        bad_upd = client.put(
            f"/api/v1/organizations/{org_id}",
            headers=headers_a,
            json={"name": "Hijacked Name"},
        )
        assert bad_upd.status_code == 403

        # Wrong claim type for INSTITUTION org rejected
        org_doc = client.post(
            "/api/v1/documents",
            headers=headers_b,
            data={"purpose": "INSTITUTION_REG", "organization_id": org_id},
            files={"file": ("aicte.pdf", VALID_PDF, "application/pdf")},
        )
        assert org_doc.status_code == 201
        bad_claim = client.post(
            "/api/v1/verifications/claims",
            headers=headers_b,
            json={
                "claim_type": "COMMUNITY",
                "organization_id": org_id,
                "document_ids": [org_doc.json()["id"]],
            },
        )
        assert bad_claim.status_code == 400

        # Add User A as MEMBER — MEMBER can view members but cannot edit org
        add_m = client.post(
            f"/api/v1/organizations/{org_id}/members",
            headers=headers_b,
            json={"email": email_a, "member_role": "MEMBER"},
        )
        assert add_m.status_code == 201
        assert len(client.get(f"/api/v1/organizations/{org_id}/members", headers=headers_a).json()) == 2
        assert (
            client.put(f"/api/v1/organizations/{org_id}", headers=headers_a, json={"name": "Nope"}).status_code
            == 403
        )
    finally:
        _cleanup_emails(created_emails)
