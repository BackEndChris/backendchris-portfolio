import re
from collections.abc import Iterator
from typing import Annotated
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from sqlalchemy.orm import Session

from app.models import KEY_PATTERN
from app.seo import build_meta
from app.services import content
from app.web import SITE_NAME, render

router = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


Db = Annotated[Session, Depends(get_session)]


def _page(
    request: Request, db: Session, template: str, *, page: str, title: str, description: str, **context
) -> HTMLResponse:
    """`title` and `description` are the defaults; "{name}" and "{role}" are filled from the content."""
    slots = content.get_slots(db)
    name = slots.get("name", SITE_NAME)
    role = slots.get("role", "")
    words = {"name": name, "role": role, "role_suffix": f", {role}" if role else ""}
    meta = build_meta(
        slots,
        site_url=request.app.state.settings.site_url,
        path=request.url.path,
        page=page,
        title=title.format(**words),
        description=description.format(**words),
    )
    return render(request, template, {"slots": slots, "site_name": name, "meta": meta, **context})


def _literal(text: str) -> str:
    return text.replace("{", "{{").replace("}", "}}")


def _case_studies(projects) -> set[str]:
    return {p.slug for p in projects if content.has_case_study(p)}


@router.get("/")
def home(request: Request, db: Db):
    items = content.get_projects(db)
    return _page(
        request,
        db,
        "pages/home.html",
        page="home",
        title="{name} | {role}",
        description="{name}{role_suffix}: projects and engineering case studies.",
        projects=items,
        case_studies=_case_studies(items),
    )


@router.get("/about")
def about(request: Request, db: Db):
    return _page(
        request,
        db,
        "pages/about.html",
        page="about",
        title="About | {name}",
        description="About {name}{role_suffix}: skills, experience and education.",
        skill_groups=content.get_skill_groups(db),
        experience=content.get_experience(db),
        education=content.get_education(db),
    )


@router.get("/projects")
def projects(request: Request, db: Db):
    items = content.get_projects(db)
    return _page(
        request,
        db,
        "pages/projects.html",
        page="projects",
        title="Projects | {name}",
        description="Projects by {name}, with engineering case studies.",
        projects=items,
        case_studies=_case_studies(items),
    )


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
    return _page(
        request,
        db,
        "pages/project.html",
        page=f"project_{item.slug}",
        title=_literal(item.title) + " | {name}",
        description=_literal(item.summary),
        project=item,
        sections=sections,
    )


@router.get("/contact")
def contact(request: Request, db: Db):
    return _page(
        request,
        db,
        "pages/contact.html",
        page="contact",
        title="Contact | {name}",
        description="How to contact {name}{role_suffix}.",
    )


@router.get("/privacy")
def privacy(request: Request, db: Db):
    return _page(
        request,
        db,
        "pages/privacy.html",
        page="privacy",
        title="Privacy | {name}",
        description="What personal data this site processes, and your rights.",
    )


@router.get("/robots.txt")
def robots(request: Request):
    site_url = request.app.state.settings.site_url
    return PlainTextResponse(f"User-agent: *\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n")


@router.get("/sitemap.xml")
def sitemap(request: Request, db: Db):
    site_url = request.app.state.settings.site_url
    paths = ["/", "/about", "/projects", "/contact", "/privacy"]
    paths += [f"/projects/{p.slug}" for p in content.get_projects(db) if content.has_case_study(p)]
    urls = "".join(f"  <url><loc>{escape(site_url + path)}</loc></url>\n" for path in paths)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}</urlset>\n"
    )
    return Response(xml, media_type="application/xml")
