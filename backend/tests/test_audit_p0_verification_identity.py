import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.adapters.email import EmailMessage, EmailSendResult
from app.core.deps import get_email_provider
from app.core.rate_limit import rate_limiter
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.enums import UserRole, VerificationClaimType, VerificationStatus
from app.models.organization import Organization
from app.models.user import User, UserRoleGrant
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


def _reg_login(client: TestClient, role: str, name: str, make_admin: bool = False) -> tuple[str, uuid.UUID, dict]:
    email = f"auditb_{uuid.uuid4().hex[:10]}@example.com"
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
        if make_admin:
            db.add(UserRoleGrant(user_id=uid, role=UserRole.PLATFORM_ADMIN.value))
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
        db.execute(delete(Organization).where(Organization.created_by_user_id.in_(uids)))
        db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(uids)))
        for u in users:
            db.delete(u)
        db.commit()


def test_org_rename_reopens_claim_and_hides_requirements_and_rejected_claims() -> None:
    client = TestClient(app)
    e_admin, _, h_admin = _reg_login(client, "EXPERT", "B Admin", make_admin=True)
    e_org, _, h_org = _reg_login(client, "INSTITUTION", "B Org Owner")
    e_exp, _, h_exp = _reg_login(client, "EXPERT", "B Expert")
    emails = [e_admin, e_org, e_exp]
    try:
        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "College",
                "name": f"Small College {uuid.uuid4().hex[:6]}",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        ).json()
        with get_session_factory()() as db:
            claim = VerificationClaim(
                organization_id=uuid.UUID(org["id"]),
                claim_type=VerificationClaimType.INSTITUTION.value,
                status=VerificationStatus.VERIFIED.value,
                submitted_at=datetime.now(timezone.utc) - timedelta(days=5),
                reviewed_at=datetime.now(timezone.utc) - timedelta(days=4),
            )
            db.add(claim)
            db.commit()
            claim_id = str(claim.id)

        client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "Python Trainer",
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
                "title": "UniqueAuditBWorkshopTitle",
                "subject": "Python",
                "description": "Two day Python faculty training session.",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "status": "PUBLISHED",
            },
        ).json()

        # Description-only edit keeps VERIFIED claim intact
        upd_desc = client.put(
            f"/api/v1/organizations/{org['id']}",
            headers=h_org,
            json={"description": "Updated non-identity description only."},
        )
        assert upd_desc.status_code == 200
        assert any(c["status"] == "VERIFIED" for c in upd_desc.json()["verification_claims"])
        search_ok = client.get("/api/v1/requirements?q=UniqueAuditBWorkshopTitle").json()
        assert search_ok["total"] == 1

        # Identity change (rename) MUST reopen VERIFIED claim -> PENDING & hide requirement
        upd_name = client.put(
            f"/api/v1/organizations/{org['id']}",
            headers=h_org,
            json={"name": f"IIT Impersonator {uuid.uuid4().hex[:5]}"},
        )
        assert upd_name.status_code == 200
        statuses = {c["status"] for c in upd_name.json()["verification_claims"]}
        assert "VERIFIED" not in statuses
        assert "PENDING" in statuses

        # Public org profile must NOT leak PENDING claim
        pub_org = client.get(f"/api/v1/organizations/{org['id']}").json()
        assert pub_org["verification_claims"] == []

        # Requirement hidden from public search, detail (outsider), and apply
        search_hidden = client.get("/api/v1/requirements?q=UniqueAuditBWorkshopTitle").json()
        assert search_hidden["total"] == 0, f"Expected 0 requirements after rename, got {search_hidden['total']}"
        assert client.get(f"/api/v1/requirements/{req['id']}").status_code == 404
        # Owner can still preview their own requirement
        assert client.get(f"/api/v1/requirements/{req['id']}", headers=h_org).status_code == 200
        apply_blocked = client.post(
            f"/api/v1/requirements/{req['id']}/applications",
            headers=h_exp,
            json={"proposal": "Trying to apply to unverified renamed org."},
        )
        assert apply_blocked.status_code in (403, 404)

        # Admin rejects claim -> still hidden and REJECTED NOT exposed publicly
        rej = client.patch(
            f"/api/v1/admin/verifications/{claim_id}",
            headers=h_admin,
            json={"status": "REJECTED", "review_note": "Name mismatch"},
        )
        assert rej.status_code == 200
        pub_after_rej = client.get(f"/api/v1/organizations/{org['id']}").json()
        assert pub_after_rej["verification_claims"] == []
        # Owner privately sees REJECTED
        priv_orgs = client.get("/api/v1/organizations/me", headers=h_org).json()
        target = next(o for o in priv_orgs if o["id"] == org["id"])
        assert any(c["status"] == "REJECTED" for c in target["verification_claims"])
    finally:
        _cleanup(emails)


def test_expert_identity_edits_reopen_matching_claims_and_hide_nonverified_publicly() -> None:
    client = TestClient(app)
    e_exp, _, h_exp = _reg_login(client, "EXPERT", "B Expert Identity")
    emails = [e_exp]
    try:
        exp = client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "Data Science Trainer",
                "qualification": "M.Tech",
                "current_organization": "Org One",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        ).json()
        with get_session_factory()() as db:
            db.add_all(
                [
                    VerificationClaim(
                        expert_profile_id=uuid.UUID(exp["id"]),
                        claim_type=VerificationClaimType.QUALIFICATION.value,
                        status=VerificationStatus.VERIFIED.value,
                    ),
                    VerificationClaim(
                        expert_profile_id=uuid.UUID(exp["id"]),
                        claim_type=VerificationClaimType.AFFILIATION.value,
                        status=VerificationStatus.VERIFIED.value,
                    ),
                    VerificationClaim(
                        expert_profile_id=uuid.UUID(exp["id"]),
                        claim_type=VerificationClaimType.IDENTITY.value,
                        status=VerificationStatus.REJECTED.value,
                    ),
                ]
            )
            db.commit()

        # Public profile must hide REJECTED identity claim
        pub1 = client.get(f"/api/v1/experts/{exp['id']}").json()
        assert all(c["status"] == "VERIFIED" for c in pub1["verification_claims"])

        # Updating ONLY qualification reopens QUALIFICATION, leaves AFFILIATION VERIFIED
        upd = client.put(
            "/api/v1/experts/me",
            headers=h_exp,
            json={
                "headline": "Data Science Trainer",
                "qualification": "PhD in AI",
                "current_organization": "Org One",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        )
        assert upd.status_code == 200
        by_type = {c["claim_type"]: c["status"] for c in upd.json()["verification_claims"]}
        assert by_type["QUALIFICATION"] == "PENDING"
        assert by_type["AFFILIATION"] == "VERIFIED"

        # Public profile hides reopened PENDING claim too
        pub2 = client.get(f"/api/v1/experts/{exp['id']}").json()
        assert all(c["status"] == "VERIFIED" for c in pub2["verification_claims"])
        assert all(c["claim_type"] != "QUALIFICATION" for c in pub2["verification_claims"])

        # Updating ONLY current_organization reopens AFFILIATION
        upd2 = client.put(
            "/api/v1/experts/me",
            headers=h_exp,
            json={
                "headline": "Data Science Trainer",
                "qualification": "PhD in AI",
                "current_organization": "Org Two",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        )
        assert upd2.status_code == 200
        by_type2 = {c["claim_type"]: c["status"] for c in upd2.json()["verification_claims"]}
        assert by_type2["AFFILIATION"] == "PENDING"
    finally:
        _cleanup(emails)


def test_admin_verifications_queue_orders_pending_oldest_first() -> None:
    client = TestClient(app)
    e_admin, _, h_admin = _reg_login(client, "EXPERT", "Queue Admin", make_admin=True)
    e_org, _, h_org = _reg_login(client, "INSTITUTION", "Queue Org")
    emails = [e_admin, e_org]
    try:
        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "College",
                "name": f"Queue College {uuid.uuid4().hex[:6]}",
                "city": "Jaipur",
                "state": "Rajasthan",
            },
        ).json()
        now = datetime.now(timezone.utc)
        with get_session_factory()() as db:
            old_pending = VerificationClaim(
                organization_id=uuid.UUID(org["id"]),
                claim_type=VerificationClaimType.INSTITUTION.value,
                status=VerificationStatus.PENDING.value,
                submitted_at=now - timedelta(days=10),
            )
            new_pending = VerificationClaim(
                organization_id=uuid.UUID(org["id"]),
                claim_type=VerificationClaimType.IDENTITY.value,
                status=VerificationStatus.PENDING.value,
                submitted_at=now - timedelta(days=1),
            )
            verified = VerificationClaim(
                organization_id=uuid.UUID(org["id"]),
                claim_type=VerificationClaimType.AFFILIATION.value,
                status=VerificationStatus.VERIFIED.value,
                submitted_at=now - timedelta(days=20),
            )
            db.add_all([new_pending, verified, old_pending])
            db.commit()
            old_id, new_id, ver_id = str(old_pending.id), str(new_pending.id), str(verified.id)

        rows = client.get("/api/v1/admin/verifications", headers=h_admin).json()
        ids = [r["id"] for r in rows]
        assert ids.index(old_id) < ids.index(new_id) < ids.index(ver_id), (
            f"Expected oldest pending first then verified; got positions "
            f"old={ids.index(old_id)}, new={ids.index(new_id)}, ver={ids.index(ver_id)}"
        )
    finally:
        _cleanup(emails)
