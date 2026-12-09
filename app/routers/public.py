import re
from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.models import KEY_PATTERN
from app.services import content
from app.web import SITE_NAME, render

router = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


Db = Annotated[Session, Depends(get_session)]


def _page(request: Request, db: Session, template: str, **context) -> HTMLResponse:
    slots = content.get_slots(db)
    return render(request, template, {"slots": slots, "site_name": slots.get("name", SITE_NAME), **context})


def _case_studies(projects) -> set[str]:
    return {p.slug for p in projects if content.has_case_study(p)}


@router.get("/")
def home(request: Request, db: Db):
    items = content.get_projects(db)
    return _page(request, db, "pages/home.html", projects=items, case_studies=_case_studies(items))


@router.get("/about")
def about(request: Request, db: Db):
    return _page(
        request,
        db,
        "pages/about.html",
        skill_groups=content.get_skill_groups(db),
        experience=content.get_experience(db),
        education=content.get_education(db),
    )


@router.get("/projects")
def projects(request: Request, db: Db):
    items = content.get_projects(db)
    return _page(request, db, "pages/projects.html", projects=items, case_studies=_case_studies(items))


@router.get("/projects/{slug}")
def project(request: Request, db: Db, slug: str):
    item = content.get_project(db, slug) if re.fullmatch(KEY_PATTERN, slug) else None
    if item is None or not content.has_case_study(item):
        raise HTTPException(status_code=404)
    sections = [
        (label, getattr(item, field))
        for field, label in content.CASE_STUDY_SECTIONS
        if getattr(item, field).strip()
    ]
    return _page(request, db, "pages/project.html", project=item, sections=sections)


@router.get("/contact")
def contact(request: Request, db: Db):
    return _page(request, db, "pages/contact.html")
