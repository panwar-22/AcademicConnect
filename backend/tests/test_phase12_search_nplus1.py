import uuid

from sqlalchemy import event, select

from app.database.session import get_engine, get_session_factory
from app.models.enums import VerificationClaimType, VerificationStatus
from app.models.expert import ExpertProfile, ExpertSkill
from app.models.marketplace import Requirement, RequirementSkill
from app.models.organization import Organization
from app.models.taxonomy import Category, Skill
from app.models.user import User
from app.models.verification import VerificationClaim
from app.services.expert_service import refresh_expert_search_vector
from app.services.search_service import search_experts, search_requirements


def test_search_queries_are_constant_no_nplus1() -> None:
    engine = get_engine()
    counter = {"n": 0}

    def _count_sql(conn, cursor, statement, parameters, context, executemany):
        counter["n"] += 1

    tag = uuid.uuid4().hex[:8]
    db = get_session_factory()()
    event.listen(engine, "before_cursor_execute", _count_sql)
    try:
        cats = list(db.scalars(select(Category).limit(6)).all())
        skill = db.scalar(select(Skill))
        assert cats and skill is not None

        owner = User(
            full_name=f"NPlusOwner {tag}",
            email=f"nplus_owner_{tag}@example.com",
            password_hash="x",
            is_active=True,
            is_email_verified=True,
        )
        exp_users = [
            User(
                full_name=f"NPlusExpert {i} {tag}",
                email=f"nplus_exp_{i}_{tag}@example.com",
                password_hash="x",
                is_active=True,
                is_email_verified=True,
            )
            for i in range(6)
        ]
        private_user = User(
            full_name=f"NPlusPrivate {tag}",
            email=f"nplus_priv_{tag}@example.com",
            password_hash="x",
            is_active=True,
            is_email_verified=True,
        )
        db.add_all([owner, private_user, *exp_users])
        db.flush()

        experts = [
            ExpertProfile(
                user_id=u.id,
                slug=f"nplus-exp-{tag}-{i}",
                headline=f"NPlusBench {tag} AI Trainer",
                bio="Optimization regression test",
                qualification="PhD",
                years_experience=i + 1,
                city="Indore",
                state="Madhya Pradesh",
                is_public=True,
            )
            for i, u in enumerate(exp_users)
        ]
        private_expert = ExpertProfile(
            user_id=private_user.id,
            slug=f"nplus-priv-{tag}",
            headline=f"NPlusBench {tag} Hidden",
            bio="Should never appear in public search",
            qualification="MTech",
            city="Indore",
            state="Madhya Pradesh",
            is_public=False,
        )
        db.add_all([*experts, private_expert])
        db.flush()

        for e in experts:
            db.add(ExpertSkill(expert_profile_id=e.id, skill_id=skill.id))
            db.add(
                VerificationClaim(
                    subject_user_id=e.user_id,
                    expert_profile_id=e.id,
                    claim_type=VerificationClaimType.EMAIL.value,
                    status=VerificationStatus.VERIFIED.value,
                )
            )

        orgs = [
            Organization(
                org_kind="INSTITUTION",
                org_type="University",
                name=f"NPlusOrg {tag} {i}",
                slug=f"nplus-org-{tag}-{i}",
                city="Bhopal",
                state="Madhya Pradesh",
                created_by_user_id=owner.id,
            )
            for i in range(6)
        ]
        db.add_all(orgs)
        db.flush()

        reqs = [
            Requirement(
                organization_id=orgs[i].id,
                category_id=cats[i % len(cats)].id,
                created_by_user_id=owner.id,
                title=f"NPlusReq {tag} Workshop {i}",
                subject="Artificial Intelligence",
                description="Batch query test",
                city="Bhopal",
                state="Madhya Pradesh",
                status="PUBLISHED",
            )
            for i in range(6)
        ]
        draft_req = Requirement(
            organization_id=orgs[0].id,
            category_id=cats[0].id,
            created_by_user_id=owner.id,
            title=f"NPlusReq {tag} Draft",
            subject="Artificial Intelligence",
            description="Must stay hidden",
            city="Bhopal",
            state="Madhya Pradesh",
            status="DRAFT",
        )
        db.add_all([*reqs, draft_req])
        db.flush()

        for i, r in enumerate(reqs):
            db.add(RequirementSkill(requirement_id=r.id, skill_id=skill.id))
            db.add(
                VerificationClaim(
                    organization_id=orgs[i].id,
                    claim_type=VerificationClaimType.INSTITUTION.value,
                    status=VerificationStatus.VERIFIED.value,
                )
            )
        db.flush()
        for e in [*experts, private_expert]:
            refresh_expert_search_vector(db, e.id)

        # Cold identity map: verify constant O(1) query counts (no N+1)
        db.expire_all()
        counter["n"] = 0
        exp_res = search_experts(db, q=f"NPlusBench {tag}", sort="experience_desc", page_size=20)
        exp_queries = counter["n"]
        assert exp_res.total == 6
        assert len(exp_res.items) == 6
        assert exp_queries == 4, f"Expected 4 queries for search_experts, got {exp_queries}"
        assert all(item.skills and item.skills[0].id == skill.id for item in exp_res.items)
        assert all(
            any(c.claim_type == "EMAIL" and c.status == "VERIFIED" for c in item.verification_claims)
            for item in exp_res.items
        )
        assert all("Hidden" not in item.headline for item in exp_res.items)
        assert [i.years_experience for i in exp_res.items] == [6, 5, 4, 3, 2, 1]

        db.expire_all()
        counter["n"] = 0
        req_res = search_requirements(db, q=f"NPlusReq {tag}", page_size=20)
        req_queries = counter["n"]
        assert req_res.total == 6
        assert len(req_res.items) == 6
        assert req_queries == 6, f"Expected 6 queries for search_requirements, got {req_queries}"
        assert all(item.organization_name.startswith(f"NPlusOrg {tag}") for item in req_res.items)
        assert all(item.category_name for item in req_res.items)
        assert all(item.skills and item.skills[0].id == skill.id for item in req_res.items)
        assert all(
            any(
                c.claim_type == "INSTITUTION" and c.status == "VERIFIED"
                for c in item.organization_verification_claims
            )
            for item in req_res.items
        )
        assert all("Draft" not in item.title for item in req_res.items)
    finally:
        event.remove(engine, "before_cursor_execute", _count_sql)
        db.rollback()
        db.close()
