"""Idempotent seed script for initial academic categories and skills."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_session_factory
from app.models.enums import SkillStatus
from app.models.taxonomy import Category, Skill
from app.services.taxonomy_service import normalize_skill_name

INITIAL_CATEGORIES: list[tuple[str, str, str, int]] = [
    ("Workshops & Hands-on Training", "workshops", "Practical technical and domain workshops.", 1),
    ("Guest Lectures", "guest-lectures", "Single or short-series expert lectures.", 2),
    ("Faculty Development Programmes", "fdp", "FDPs and upskilling tracks for educators.", 3),
    ("Seminars & Conferences", "seminars-conferences", "Keynotes, panels, and academic talks.", 4),
    ("Visiting Faculty", "visiting-faculty", "Semester or module-based visiting teaching.", 5),
    ("External Examinations & Viva", "external-exams", "Evaluators, examiners, and viva panels.", 6),
    ("Project Mentoring", "project-mentoring", "Capstone, thesis, and hackathon mentorship.", 7),
    ("Research Collaborations", "research-collaborations", "Joint research, grants, and publications.", 8),
    ("Industry Training", "industry-training", "Placement readiness and applied industry skills.", 9),
]

INITIAL_SKILLS: list[tuple[str, str, str]] = [
    ("Artificial Intelligence", "artificial-intelligence", "workshops"),
    ("Generative AI", "generative-ai", "workshops"),
    ("Machine Learning", "machine-learning", "workshops"),
    ("Python", "python", "workshops"),
    ("Data Science", "data-science", "workshops"),
    ("Deep Learning", "deep-learning", "workshops"),
    ("Cybersecurity", "cybersecurity", "guest-lectures"),
    ("Cloud Computing", "cloud-computing", "industry-training"),
    ("Full-Stack Web Development", "full-stack-web-development", "industry-training"),
    ("Database Systems & SQL", "database-systems-sql", "visiting-faculty"),
    ("IoT & Embedded Systems", "iot-embedded-systems", "workshops"),
    ("Blockchain", "blockchain", "seminars-conferences"),
    ("Research Methodology", "research-methodology", "fdp"),
    ("Academic Writing", "academic-writing", "research-collaborations"),
    ("Finance & Analytics", "finance-analytics", "guest-lectures"),
    ("Entrepreneurship & Startups", "entrepreneurship-startups", "seminars-conferences"),
    ("Communication & Soft Skills", "communication-soft-skills", "industry-training"),
    ("Curriculum Design", "curriculum-design", "fdp"),
]


def seed_taxonomy(db: Session) -> tuple[int, int]:
    slug_to_category: dict[str, Category] = {}
    categories_created = 0
    for name, slug, description, sort_order in INITIAL_CATEGORIES:
        existing = db.scalar(select(Category).where(Category.slug == slug))
        if existing is None:
            existing = Category(
                name=name,
                slug=slug,
                description=description,
                sort_order=sort_order,
                is_active=True,
            )
            db.add(existing)
            db.flush()
            categories_created += 1
        slug_to_category[slug] = existing

    skills_created = 0
    for name, slug, category_slug in INITIAL_SKILLS:
        existing = db.scalar(select(Skill).where(Skill.slug == slug))
        if existing is None:
            category = slug_to_category.get(category_slug)
            db.add(
                Skill(
                    name=name,
                    normalized_name=normalize_skill_name(name),
                    slug=slug,
                    category_id=category.id if category else None,
                    status=SkillStatus.APPROVED.value,
                    is_active=True,
                )
            )
            skills_created += 1

    db.commit()
    return categories_created, skills_created


def main() -> None:
    session_factory = get_session_factory()
    with session_factory() as db:
        cats, skills = seed_taxonomy(db)
        print(f"Seed complete: {cats} categories created, {skills} skills created.")


if __name__ == "__main__":
    main()
