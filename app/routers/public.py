import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app.models import KEY_PATTERN
from app.seo import build_meta
from app.services import content, media, slots
from app.web import LEGAL_PRIVACY_PATH, SITE_NAME, render

router = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


Db = Annotated[Session, Depends(get_session)]


def get_route(path: str):
    """A page that also answers HEAD, which monitors and link checkers use."""
    return router.api_route(path, methods=["GET", "HEAD"])


@dataclass(frozen=True)
class _Site:
    """The content every page needs, and the name and role used to build default titles."""

    slots: dict[str, str]

    @property
    def name(self) -> str:
        return self.slots.get("name", "").strip() or SITE_NAME

    @property
    def role(self) -> str:
        return self.slots.get("role", "").strip()

    @property
    def name_and_role(self) -> str:
        return f"{self.name}, {self.role}" if self.role else self.name


def _site(db: Session) -> _Site:
    return _Site(content.get_slots(db))


def _page(
    request: Request, site: _Site, template: str, *, page: str, title: str, description: str, **context
) -> HTMLResponse:
    """`title` and `description` are the defaults; content slots can override them."""
    media_dir = request.app.state.settings.media_dir
    # A picture whose file is gone (a restore without the volume) is treated as not set.
    values = {
        key: value
        for key, value in site.slots.items()
        if not (key in slots.IMAGE_KEYS and media.is_missing(media_dir, value))
    }
    meta = build_meta(
        values,
        site_url=request.app.state.settings.site_url,
        path=request.url.path,
        page=page,
        title=title,
        description=description,
        name=site.name,
        role=site.role,
    )
    return render(
        request,
        template,
        {
            "slots": values,
            "site_name": site.name,
            "meta": meta,
            # Production hides empty sections; elsewhere they are marked so the gap is visible.
            "show_placeholders": request.app.state.settings.app_env != "production",
            **context,
        },
    )


def _case_studies(projects) -> set[str]:
    return {p.slug for p in projects if content.has_case_study(p)}


def public_paths(projects) -> list[str]:
    """Every page a visitor can reach, as listed in the sitemap and checked before a release."""
    paths = ["/", "/about", "/projects", "/contact"]
    return paths + [f"/projects/{p.slug}" for p in projects if content.has_case_study(p)]


@get_route("/")
def home(request: Request, db: Db):
    site = _site(db)
    items = content.get_projects(db)
    case_studies = _case_studies(items)
    offers = "projects and engineering case studies" if case_studies else "projects" if items else ""
    return _page(
        request,
        site,
        "pages/home.html",
        page="home",
        title=" | ".join(part for part in (site.name, site.role) if part),
        description=f"{site.name_and_role}: {offers}." if offers else f"{site.name_and_role}.",
        projects=items,
        case_studies=case_studies,
    )


@get_route("/about")
def about(request: Request, db: Db):
    site = _site(db)
    skill_groups = content.get_skill_groups(db)
    experience = content.get_experience(db)
    education = content.get_education(db)
    certifications = content.get_certifications(db)
    parts = [
        label
        for label, items in (
            ("skills", skill_groups),
            ("experience", experience),
            ("education", education),
            ("certifications", certifications),
        )
        if items
    ]
    listed = ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else "".join(parts)
    return _page(
        request,
        site,
        "pages/about.html",
        page="about",
        title=f"About | {site.name}",
        description=f"About {site.name_and_role}: {listed}." if listed else f"About {site.name_and_role}.",
        skill_groups=skill_groups,
        experience=experience,
        education=education,
        certifications=certifications,
    )


@get_route("/projects")
def projects(request: Request, db: Db):
    site = _site(db)
    items = content.get_projects(db)
    case_studies = _case_studies(items)
    return _page(
        request,
        site,
        "pages/projects.html",
        page="projects",
        title=f"Projects | {site.name}",
        description=f"Projects by {site.name}"
        + (", with engineering case studies." if case_studies else "."),
        projects=items,
        case_studies=case_studies,
    )


@get_route("/projects/{slug}")
def project(request: Request, db: Db, slug: str):
    # /projects/<slug>/demo is reserved for the interactive demos of a later phase.
    item = content.get_project(db, slug) if re.fullmatch(KEY_PATTERN, slug) else None
    if item is None or not content.has_case_study(item):
        raise HTTPException(status_code=404)
    site = _site(db)
    sections = [
        (label, getattr(item, field))
        for field, label in content.CASE_STUDY_SECTIONS
        if getattr(item, field).strip()
    ]
    return _page(
        request,
        site,
        "pages/project.html",
        page=f"project_{item.slug}",
        title=f"{item.title} | {site.name}",
        description=item.summary,
        project=item,
        sections=sections,
    )


@get_route("/contact")
def contact(request: Request, db: Db):
    site = _site(db)
    return _page(
        request,
        site,
        "pages/contact.html",
        page="contact",
        title=f"Contact | {site.name}",
        description=f"How to contact {site.name_and_role}.",
    )


@get_route("/media/{name}")
def media_file(request: Request, name: str):
    path = media.path_of(request.app.state.settings.media_dir, media.URL_PREFIX + name)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/jpeg")


@get_route("/privacy")
def privacy() -> RedirectResponse:
    """The legal pages are served in front of the app (Infra's Caddy); the old address leads to them."""
    return RedirectResponse(LEGAL_PRIVACY_PATH, status_code=308)


@get_route("/robots.txt")
def robots(request: Request):
    site_url = request.app.state.settings.site_url
    return PlainTextResponse(f"User-agent: *\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n")


@get_route("/sitemap.xml")
def sitemap(request: Request, db: Db):
    site_url = request.app.state.settings.site_url
    paths = public_paths(content.get_projects(db))
    urls = "".join(f"  <url><loc>{escape(site_url + path)}</loc></url>\n" for path in paths)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}</urlset>\n"
    )
    return Response(xml, media_type="application/xml")
