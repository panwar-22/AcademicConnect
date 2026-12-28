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
from app.models.taxonomy import Category, Skill
from app.models.user import User


class NoOpEmail:
    def send(self, message: EmailMessage) -> EmailSendResult:
        return EmailSendResult(provider="noop", message_id="noop")


@pytest.fixture(autouse=True)
def _deps():
    app.dependency_overrides[get_email_provider] = lambda: NoOpEmail()
    rate_limiter.reset()
    yield
    app.dependency_overrides.pop(get_email_provider, None)


def _reg_login(client: TestClient, name: str) -> tuple[str, dict]:
    email = f"audite_{uuid.uuid4().hex[:10]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPassword123",
            "initial_role": "EXPERT",
            "accept_terms": True,
            "accept_privacy_policy": True,
        },
    )
    assert reg.status_code == 201, reg.text
    with get_session_factory()() as db:
        u = db.scalar(select(User).where(User.email == email))
        u.is_email_verified = True
        db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
    assert login.status_code == 200
    return email, {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_expert_search_finds_by_skill_area_partial_name_and_tracks_updates() -> None:
    client = TestClient(app)
    tag = uuid.uuid4().hex[:8]
    skill_token = f"QubitSkill{tag}"
    area_token = f"AstroArea{tag}"
    name_token = f"ZorbaName{tag}"
    created_emails: list[str] = []
    created_skill_ids: list[uuid.UUID] = []

    try:
        with get_session_factory()() as db:
            cat = db.scalar(select(Category).limit(1))
            assert cat is not None
            skill_a = Skill(
                category_id=cat.id,
                name=skill_token,
                normalized_name=skill_token.lower(),
                slug=f"qubitskill-{tag}",
                status="APPROVED",
                is_active=True,
            )
            skill_b = Skill(
                category_id=cat.id,
                name=f"BioSkill{tag}",
                normalized_name=f"bioskill{tag}",
                slug=f"bioskill-{tag}",
                status="APPROVED",
                is_active=True,
            )
            db.add_all([skill_a, skill_b])
            db.commit()
            skill_a_id, skill_b_id = skill_a.id, skill_b.id
            created_skill_ids.extend([skill_a_id, skill_b_id])

        e_exp, h_exp = _reg_login(client, f"Dr. {name_token} Verma")
        e_priv, h_priv = _reg_login(client, f"Hidden {name_token}")
        created_emails.extend([e_exp, e_priv])

        exp = client.post(
            "/api/v1/experts/profile",
            headers=h_exp,
            json={
                "headline": "General Faculty Member",
                "bio": "Experienced lecturer in higher education.",
                "qualification": "PhD",
                "areas_of_expertise": [area_token],
                "city": "Indore",
                "state": "Madhya Pradesh",
                "is_public": True,
            },
        )
        assert exp.status_code == 201, exp.text
        exp_id = exp.json()["id"]

        # Private expert should never show up even when matching skill/name
        client.post(
            "/api/v1/experts/profile",
            headers=h_priv,
            json={
                "headline": "Private Faculty",
                "qualification": "PhD",
                "areas_of_expertise": [area_token],
                "city": "Indore",
                "state": "Madhya Pradesh",
                "is_public": False,
            },
        )

        # Attach skill_a
        upd_skills = client.put(
            "/api/v1/experts/me/skills",
            headers=h_exp,
            json={"skill_ids": [str(skill_a_id)]},
        )
        assert upd_skills.status_code == 200, upd_skills.text

        # 1. Search by linked skill name MUST find expert
        res_skill = client.get(f"/api/v1/experts?q={skill_token}").json()
        assert [i["id"] for i in res_skill["items"]] == [exp_id], (
            f"Expected skill search for {skill_token} to find expert, got {res_skill['total']}"
        )

        # 2. Search by areas_of_expertise MUST find expert (and NOT private expert)
        res_area = client.get(f"/api/v1/experts?q={area_token}").json()
        assert [i["id"] for i in res_area["items"]] == [exp_id], (
            f"Expected area search for {area_token} to find expert, got {res_area['total']}"
        )

        # 3. Partial name search + relevance sort
        res_name = client.get(f"/api/v1/experts?q={name_token.lower()}&sort=relevance").json()
        assert [i["id"] for i in res_name["items"]] == [exp_id]

        # 4. Replacing skill_a with skill_b updates search index immediately
        assert (
            client.put(
                "/api/v1/experts/me/skills",
                headers=h_exp,
                json={"skill_ids": [str(skill_b_id)]},
            ).status_code
            == 200
        )
        assert client.get(f"/api/v1/experts?q={skill_token}").json()["total"] == 0
        assert client.get(f"/api/v1/experts?q=BioSkill{tag}").json()["total"] == 1
    finally:
        with get_session_factory()() as db:
            users = db.scalars(select(User).where(User.email.in_(created_emails))).all()
            uids = [u.id for u in users]
            if uids:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id.in_(uids)))
            for u in users:
                db.delete(u)
            if created_skill_ids:
                db.execute(delete(Skill).where(Skill.id.in_(created_skill_ids)))
            db.commit()
