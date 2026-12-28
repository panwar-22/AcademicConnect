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
from app.models.enums import UserRole, VerificationClaimType, VerificationStatus
from app.models.expert import ExpertSkill
from app.models.organization import Organization
from app.models.taxonomy import Category, Skill
from app.models.user import User, UserRoleGrant
from app.models.verification import VerificationClaim
from app.services.expert_service import refresh_expert_search_vector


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
    verified_email: bool = False,
    make_admin: bool = False,
) -> tuple[str, uuid.UUID, dict]:
    email = f"cskill_{uuid.uuid4().hex[:10]}@example.com"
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
        u.is_email_verified = verified_email
        if make_admin:
            db.add(UserRoleGrant(user_id=uid, role=UserRole.PLATFORM_ADMIN.value))
        db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
    assert login.status_code == 200
    return email, uid, {"Authorization": f"Bearer {login.json()['access_token']}"}


def _cleanup(emails: list[str], skill_ids: list[uuid.UUID]) -> None:
    with get_session_factory()() as db:
        if skill_ids:
            db.execute(delete(Skill).where(Skill.id.in_(skill_ids)))
        users = db.scalars(select(User).where(User.email.in_(emails))).all()
        uids = [u.id for u in users]
        if uids:
            db.execute(delete(Organization).where(Organization.created_by_user_id.in_(uids)))
            db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(uids)))
        for u in users:
            db.delete(u)
        db.commit()


def test_custom_skill_suggestion_approval_rejection_privacy_and_search() -> None:
    client = TestClient(app)
    tag = uuid.uuid4().hex[:8]
    approve_name = f"Quantum   Computing {tag}"
    approve_clean = f"Quantum Computing {tag}"
    reject_name = f"SpamSkill {tag}"
    admin_name = f"AdminSkill {tag}"

    emails: list[str] = []
    skill_ids: list[uuid.UUID] = []
    try:
        # Unverified expert can still suggest skills (Decision 2)
        e_exp, _, h_exp = _reg_login(client, "EXPERT", "Skill Expert", verified_email=False)
        e_other, _, h_other = _reg_login(client, "INSTITUTION", "Other User", verified_email=True)
        e_admin, _, h_admin = _reg_login(client, "EXPERT", "Skill Admin", verified_email=True, make_admin=True)
        emails.extend([e_exp, e_other, e_admin])

        # Unauthenticated rejected
        assert client.post("/api/v1/skills/suggestions", json={"name": approve_name}).status_code == 401

        # Invalid inputs rejected (422)
        for bad in ("", "A", "   ", "!!!", "bad\x00name"):
            assert client.post("/api/v1/skills/suggestions", headers=h_exp, json={"name": bad}).status_code == 422

        with get_session_factory()() as db:
            cat_id = str(db.scalar(select(Category.id).limit(1)))

        # 1. Suggest skill -> 201 PENDING, is_active=False
        s_res = client.post(
            "/api/v1/skills/suggestions",
            headers=h_exp,
            json={"name": approve_name, "category_id": cat_id},
        )
        assert s_res.status_code == 201, s_res.text
        s_data = s_res.json()
        skill_id = uuid.UUID(s_data["id"])
        skill_ids.append(skill_id)
        assert s_data["name"] == approve_clean
        assert s_data["normalized_name"] == approve_clean.lower()
        assert s_data["status"] == "PENDING"
        assert s_data["is_active"] is False

        # 2. Duplicate normalized suggestion (case + whitespace) -> 409
        dup = client.post(
            "/api/v1/skills/suggestions",
            headers=h_other,
            json={"name": approve_clean.upper()},
        )
        assert dup.status_code == 409

        # 3. Caller sees own suggestion; other user does not
        mine = client.get("/api/v1/skills/my-suggestions", headers=h_exp).json()
        assert [x["id"] for x in mine] == [str(skill_id)]
        assert client.get("/api/v1/skills/my-suggestions", headers=h_other).json() == []

        # 4. Pending skill NOT in public catalog
        pub = client.get(f"/api/v1/skills?q={tag}").json()
        assert pub == []

        # 5. Pending skill CANNOT be attached to expert profile or requirement
        exp = client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "Quantum Trainer",
                "qualification": "PhD",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        ).json()
        assert (
            client.put(
                "/api/v1/experts/me/skills",
                headers=h_exp,
                json={"skill_ids": [str(skill_id)]},
            ).status_code
            == 400
        )

        org = client.post(
            "/api/v1/organizations",
            headers=h_other,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "University",
                "name": f"Skill Uni {tag}",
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
        assert (
            client.post(
                "/api/v1/requirements",
                headers=h_other,
                json={
                    "organization_id": org["id"],
                    "category_id": cat_id,
                    "title": "Req with pending skill",
                    "subject": "Quantum",
                    "description": "Should fail because skill is still pending.",
                    "city": "Bhopal",
                    "state": "Madhya Pradesh",
                    "skill_ids": [str(skill_id)],
                    "status": "DRAFT",
                },
            ).status_code
            == 400
        )

        # Even if directly linked in DB, pending skill must NOT enter search_vector
        with get_session_factory()() as db:
            db.add(ExpertSkill(expert_profile_id=uuid.UUID(exp["id"]), skill_id=skill_id))
            db.flush()
            refresh_expert_search_vector(db, uuid.UUID(exp["id"]))
            db.commit()
        assert client.get(f"/api/v1/experts?q={tag}").json()["total"] == 0
        with get_session_factory()() as db:
            db.execute(delete(ExpertSkill).where(ExpertSkill.skill_id == skill_id))
            db.commit()

        # 6. Non-admin blocked from admin skills endpoints (403)
        assert client.get("/api/v1/admin/skills", headers=h_exp).status_code == 403
        assert (
            client.patch(
                f"/api/v1/admin/skills/{skill_id}",
                headers=h_exp,
                json={"status": "APPROVED"},
            ).status_code
            == 403
        )

        # 7. Admin approves -> becomes public, attachable, and searchable!
        admin_list = client.get("/api/v1/admin/skills?status=PENDING", headers=h_admin).json()
        assert any(s["id"] == str(skill_id) for s in admin_list)

        app_res = client.patch(
            f"/api/v1/admin/skills/{skill_id}",
            headers=h_admin,
            json={"status": "APPROVED", "review_note": "Valid academic topic."},
        )
        assert app_res.status_code == 200
        assert app_res.json()["status"] == "APPROVED"
        assert app_res.json()["is_active"] is True

        pub_after = client.get(f"/api/v1/skills?q={tag}").json()
        assert [x["id"] for x in pub_after] == [str(skill_id)]

        assert (
            client.put(
                "/api/v1/experts/me/skills",
                headers=h_exp,
                json={"skill_ids": [str(skill_id)]},
            ).status_code
            == 200
        )
        assert client.get(f"/api/v1/experts?q={tag}").json()["total"] == 1

        # 8. Suggest + reject flow
        rej_s = client.post("/api/v1/skills/suggestions", headers=h_exp, json={"name": reject_name})
        assert rej_s.status_code == 201
        rej_id = uuid.UUID(rej_s.json()["id"])
        skill_ids.append(rej_id)

        rej_admin = client.patch(
            f"/api/v1/admin/skills/{rej_id}",
            headers=h_admin,
            json={"status": "REJECTED", "review_note": "Not an academic skill."},
        )
        assert rej_admin.status_code == 200
        assert rej_admin.json()["is_active"] is False

        assert client.get(f"/api/v1/skills?q=SpamSkill{tag}").json() == []
        # Caller sees REJECTED + note privately
        mine2 = client.get("/api/v1/skills/my-suggestions", headers=h_exp).json()
        rej_entry = next(x for x in mine2 if x["id"] == str(rej_id))
        assert rej_entry["status"] == "REJECTED"
        assert rej_entry["review_note"] == "Not an academic skill."
        # Cannot re-submit rejected skill
        assert (
            client.post("/api/v1/skills/suggestions", headers=h_other, json={"name": reject_name}).status_code
            == 409
        )

        # 9. Admin create skill sets normalized_name and rejects normalized duplicates
        created_adm = client.post(
            "/api/v1/admin/skills",
            headers=h_admin,
            json={"name": admin_name, "category_id": cat_id},
        )
        assert created_adm.status_code == 201
        skill_ids.append(uuid.UUID(created_adm.json()["id"]))
        assert (
            client.post(
                "/api/v1/admin/skills",
                headers=h_admin,
                json={"name": admin_name.lower()},
            ).status_code
            == 409
        )

        # 10. Audit events recorded
        logs = client.get("/api/v1/admin/audit-logs", headers=h_admin).json()
        actions = {item["action"] for item in logs}
        assert {"SKILL_SUGGESTED", "SKILL_APPROVED", "SKILL_REJECTED"}.issubset(actions)
    finally:
        _cleanup(emails, skill_ids)


def test_concurrent_duplicate_skill_suggestions_real_postgres() -> None:
    client = TestClient(app)
    tag = uuid.uuid4().hex[:8]
    e1, _, h1 = _reg_login(client, "EXPERT", "Race Skill 1")
    e2, _, h2 = _reg_login(client, "INSTITUTION", "Race Skill 2")
    emails = [e1, e2]
    skill_ids: list[uuid.UUID] = []
    try:
        variants = [f"Edge Robotics {tag}", f"edge   robotics {tag.upper()}"]

        def submit(pair: tuple[dict, str]) -> tuple[int, str | None]:
            hdr, name = pair
            c = TestClient(app)
            r = c.post("/api/v1/skills/suggestions", headers=hdr, json={"name": name})
            return r.status_code, (r.json().get("id") if r.status_code == 201 else None)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, [(h1, variants[0]), (h2, variants[1])]))

        for _, sid in results:
            if sid:
                skill_ids.append(uuid.UUID(sid))

        codes = sorted(code for code, _ in results)
        assert codes == [201, 409], f"Expected [201, 409], got {codes}"
        assert len(skill_ids) == 1
    finally:
        _cleanup(emails, skill_ids)
