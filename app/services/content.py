"""Read-only queries for the public pages."""

from itertools import groupby

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Certification, ContentSlot, Education, Experience, Project, Skill

CASE_STUDY_SECTIONS = (
    ("problem", "Problem"),
    ("architecture", "Architecture"),
    ("decisions", "Technical decisions"),
    ("challenges", "Challenges"),
    ("trade_offs", "Trade-offs"),
    ("testing", "Testing"),
    ("lessons", "Lessons learned"),
)


def has_case_study(project: Project) -> bool:
    return any(getattr(project, field).strip() for field, _ in CASE_STUDY_SECTIONS)


def get_slots(session: Session) -> dict[str, str]:
    return {slot.key: slot.value for slot in session.scalars(select(ContentSlot))}


def german_category(group: list[Skill]) -> str:
    """A category's German name is written on any one of its skills (the panel keeps them equal)."""
    return next((s.category_de.strip() for s in group if s.category_de.strip()), "")


def get_skill_groups(session: Session, lang: str = "en") -> list[tuple[str, list[str]]]:
    """Skills by category. A category is placed by the lowest order number among its skills.

    In German, a category without a German name is left out, like any entry not yet translated.
    """
    skills = session.scalars(select(Skill).order_by(Skill.category, Skill.sort_order, Skill.name))
    groups = [(category, list(group)) for category, group in groupby(skills, lambda s: s.category)]
    groups.sort(key=lambda g: (min(s.sort_order for s in g[1]), g[0]))
    if lang == "de":
        named = [(german_category(group), group) for _, group in groups]
        return [(label, [s.name for s in group]) for label, group in named if label]
    return [(category, [s.name for s in group]) for category, group in groups]


def get_certifications(session: Session) -> list[Certification]:
    order = (Certification.sort_order, Certification.issued_date.desc().nulls_last(), Certification.id)
    return list(session.scalars(select(Certification).order_by(*order)))


def get_experience(session: Session) -> list[Experience]:
    order = (Experience.sort_order, Experience.start_date.desc(), Experience.id)
    return list(session.scalars(select(Experience).order_by(*order)))


def get_education(session: Session) -> list[Education]:
    order = (Education.sort_order, Education.start_date.desc(), Education.id)
    return list(session.scalars(select(Education).order_by(*order)))


def get_projects(session: Session) -> list[Project]:
    return list(session.scalars(select(Project).order_by(Project.sort_order, Project.slug)))


def get_project(session: Session, slug: str) -> Project | None:
    return session.get(Project, slug)
