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
from app.models.enums import VerificationClaimType, VerificationStatus
from app.models.expert import ExpertProfile
from app.models.organization import Organization
from app.models.trust import Review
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


def _reg_login(
    client: TestClient,
    role: str,
    name: str,
    *,
    verified_email: bool = True,
) -> tuple[str, uuid.UUID, dict]:
    email = f"audita_{uuid.uuid4().hex[:10]}@example.com"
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
    user_id = uuid.UUID(reg.json()["id"])
    if verified_email:
        with get_session_factory()() as db:
            u = db.get(User, user_id)
            u.is_email_verified = True
            db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
    assert login.status_code == 200, login.text
    return email, user_id, {"Authorization": f"Bearer {login.json()['access_token']}"}


def _verify_org(org_id: str) -> None:
    with get_session_factory()() as db:
        db.add(
            VerificationClaim(
                organization_id=uuid.UUID(org_id),
                claim_type=VerificationClaimType.INSTITUTION.value,
                status=VerificationStatus.VERIFIED.value,
            )
        )
        db.commit()


def _cleanup(emails: list[str]) -> None:
    with get_session_factory()() as db:
        users = db.scalars(select(User).where(User.email.in_(emails))).all()
        if not users:
            return
        user_ids = [u.id for u in users]
        org_ids = list(
            db.scalars(select(Organization.id).where(Organization.created_by_user_id.in_(user_ids))).all()
        )
        exp_ids = list(
            db.scalars(select(ExpertProfile.id).where(ExpertProfile.user_id.in_(user_ids))).all()
        )
        db.execute(delete(Review).where(Review.reviewer_user_id.in_(user_ids)))
        if org_ids:
            db.execute(delete(Review).where(Review.organization_id.in_(org_ids)))
        if exp_ids:
            db.execute(delete(Review).where(Review.expert_profile_id.in_(exp_ids)))
        db.execute(delete(Organization).where(Organization.created_by_user_id.in_(user_ids)))
        db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(user_ids)))
        for user in users:
            db.delete(user)
        db.commit()


def _setup_accepted_application(client: TestClient) -> dict:
    e_org, id_org, h_org = _reg_login(client, "INSTITUTION", "Audit Org Owner")
    e_exp, id_exp, h_exp = _reg_login(client, "EXPERT", "Audit Expert")
    e_other, _, h_other = _reg_login(client, "EXPERT", "Unrelated Expert")
    e_unver, _, h_unver = _reg_login(client, "EXPERT", "Unverified Reviewer", verified_email=False)
    e_member, _, h_member = _reg_login(client, "INSTITUTION", "Org Staff Member")

    org = client.post(
        "/api/v1/organizations",
        headers=h_org,
        json={
            "org_kind": "INSTITUTION",
            "org_type": "College",
            "name": f"Audit College {uuid.uuid4().hex[:6]}",
            "city": "Bhopal",
            "state": "Madhya Pradesh",
        },
    ).json()
    _verify_org(org["id"])

    client.post(
        f"/api/v1/organizations/{org['id']}/members",
        headers=h_org,
        json={"email": e_member, "member_role": "MEMBER"},
    )

    exp = client.post(
        "/api/v1/experts/profile",
        headers=h_exp,
        json={
            "headline": "AI Trainer",
            "qualification": "PhD",
            "city": "Indore",
            "state": "Madhya Pradesh",
        },
    ).json()
    other_exp = client.post(
        "/api/v1/experts/profile",
        headers=h_other,
        json={
            "headline": "Physics Trainer",
            "qualification": "MSc",
            "city": "Pune",
            "state": "Maharashtra",
        },
    ).json()

    cat_id = client.get("/api/v1/categories").json()[0]["id"]
    req = client.post(
        "/api/v1/requirements",
        headers=h_org,
        json={
            "organization_id": org["id"],
            "category_id": cat_id,
            "title": "AI Workshop",
            "subject": "AI",
            "description": "Two day AI workshop for faculty.",
            "city": "Bhopal",
            "state": "Madhya Pradesh",
            "status": "PUBLISHED",
        },
    ).json()
    app_row = client.post(
        f"/api/v1/requirements/{req['id']}/applications",
        headers=h_exp,
        json={"proposal": "I would love to deliver this workshop."},
    ).json()
    accept = client.patch(
        f"/api/v1/applications/{app_row['id']}/status",
        headers=h_org,
        json={"status": "ACCEPTED"},
    )
    assert accept.status_code == 200

    return {
        "emails": [e_org, e_exp, e_other, e_unver, e_member],
        "org": org,
        "exp": exp,
        "other_exp": other_exp,
        "req": req,
        "app": app_row,
        "h_org": h_org,
        "h_exp": h_exp,
        "h_other": h_other,
        "h_unver": h_unver,
        "h_member": h_member,
        "e_exp": e_exp,
        "id_org": id_org,
        "id_exp": id_exp,
    }


def test_review_integrity_blocks_self_forged_and_duplicate_reviews() -> None:
    client = TestClient(app)
    ctx = _setup_accepted_application(client)
    try:
        # 1. Expert trying to self-review by supplying expert_profile_id -> 422
        r_self = client.post(
            "/api/v1/reviews",
            headers=ctx["h_exp"],
            json={
                "application_id": ctx["app"]["id"],
                "expert_profile_id": ctx["exp"]["id"],
                "rating": 5,
                "comment": "I am amazing",
            },
        )
        assert r_self.status_code == 422, f"Expected 422 for self-review payload, got {r_self.status_code}: {r_self.text}"

        # 2. Expert trying to rate an unrelated expert -> 422
        r_other_subj = client.post(
            "/api/v1/reviews",
            headers=ctx["h_exp"],
            json={
                "application_id": ctx["app"]["id"],
                "expert_profile_id": ctx["other_exp"]["id"],
                "rating": 5,
                "comment": "Reviewing unrelated expert",
            },
        )
        assert r_other_subj.status_code == 422, r_other_subj.text

        # 3. Unverified email user -> 403
        r_unver = client.post(
            "/api/v1/reviews",
            headers=ctx["h_unver"],
            json={"application_id": ctx["app"]["id"], "rating": 5},
        )
        assert r_unver.status_code == 403, r_unver.text

        # 4. Non-participant -> 403
        r_non = client.post(
            "/api/v1/reviews",
            headers=ctx["h_other"],
            json={"application_id": ctx["app"]["id"], "rating": 4},
        )
        assert r_non.status_code == 403, r_non.text

        # 5. Plain MEMBER (not OWNER/ADMIN) cannot review for org -> 403
        r_member = client.post(
            "/api/v1/reviews",
            headers=ctx["h_member"],
            json={"application_id": ctx["app"]["id"], "rating": 4},
        )
        assert r_member.status_code == 403, r_member.text

        # 6. Org OWNER reviews accepted application (subject derived server-side)
        r_org_ok = client.post(
            "/api/v1/reviews",
            headers=ctx["h_org"],
            json={"application_id": ctx["app"]["id"], "rating": 5, "comment": "Great workshop."},
        )
        assert r_org_ok.status_code == 201, r_org_ok.text
        assert r_org_ok.json()["expert_profile_id"] == ctx["exp"]["id"]
        assert r_org_ok.json()["organization_id"] is None

        # 7. Duplicate org review on same application -> 409
        r_org_dup = client.post(
            "/api/v1/reviews",
            headers=ctx["h_org"],
            json={"application_id": ctx["app"]["id"], "rating": 5, "comment": "Duplicate"},
        )
        assert r_org_dup.status_code == 409, r_org_dup.text

        # 8. Expert reviews org (subject derived server-side)
        r_exp_ok = client.post(
            "/api/v1/reviews",
            headers=ctx["h_exp"],
            json={"application_id": ctx["app"]["id"], "rating": 5, "comment": "Smooth coordination."},
        )
        assert r_exp_ok.status_code == 201, r_exp_ok.text
        assert r_exp_ok.json()["organization_id"] == ctx["org"]["id"]
        assert r_exp_ok.json()["expert_profile_id"] is None

        # 9. Duplicate expert review -> 409
        r_exp_dup = client.post(
            "/api/v1/reviews",
            headers=ctx["h_exp"],
            json={"application_id": ctx["app"]["id"], "rating": 4, "comment": "Duplicate"},
        )
        assert r_exp_dup.status_code == 409, r_exp_dup.text

        # 10. Dual-role user (expert is added as org ADMIN) cannot review -> 403
        add_res = client.post(
            f"/api/v1/organizations/{ctx['org']['id']}/members",
            headers=ctx["h_org"],
            json={"email": ctx["e_exp"], "member_role": "ADMIN"},
        )
        assert add_res.status_code in (200, 201)
        inv = client.post(
            "/api/v1/invitations",
            headers=ctx["h_org"],
            json={
                "organization_id": ctx["org"]["id"],
                "expert_profile_id": ctx["exp"]["id"],
                "message": "Follow-up session",
            },
        )
        assert inv.status_code == 201, inv.text
        client.patch(
            f"/api/v1/invitations/{inv.json()['id']}/respond",
            headers=ctx["h_exp"],
            json={"status": "ACCEPTED"},
        )
        r_dual = client.post(
            "/api/v1/reviews",
            headers=ctx["h_exp"],
            json={"invitation_id": inv.json()["id"], "rating": 5},
        )
        assert r_dual.status_code == 403, r_dual.text
    finally:
        _cleanup(ctx["emails"])


def test_review_integrity_invitation_and_concurrent_uniqueness() -> None:
    client = TestClient(app)
    e_org, _, h_org = _reg_login(client, "INSTITUTION", "Inv Org")
    e_exp, _, h_exp = _reg_login(client, "EXPERT", "Inv Expert")
    emails = [e_org, e_exp]
    try:
        org = client.post(
            "/api/v1/organizations",
            headers=h_org,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "University",
                "name": f"Inv Uni {uuid.uuid4().hex[:6]}",
                "city": "Delhi",
                "state": "Delhi",
            },
        ).json()
        _verify_org(org["id"])
        exp = client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "ML Expert",
                "qualification": "PhD",
                "city": "Noida",
                "state": "Uttar Pradesh",
            },
        ).json()
        inv = client.post(
            "/api/v1/invitations",
            headers=h_org,
            json={
                "organization_id": org["id"],
                "expert_profile_id": exp["id"],
                "message": "Guest lecture invite",
            },
        ).json()
        client.patch(
            f"/api/v1/invitations/{inv['id']}/respond",
            headers=h_exp,
            json={"status": "ACCEPTED"},
        )

        def submit_org_review() -> int:
            c = TestClient(app)
            r = c.post(
                "/api/v1/reviews",
                headers=h_org,
                json={"invitation_id": inv["id"], "rating": 5, "comment": "Parallel attempt"},
            )
            return r.status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(lambda _: submit_org_review(), range(2)))
        assert codes == [201, 409], f"Expected [201, 409], got {codes}"
    finally:
        _cleanup(emails)
