import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app import i18n
from app.models import KEY_PATTERN
from app.seo import build_meta
from app.services import content, media, slots, translation
from app.web import LEGAL_IMPRINT_PATH, LEGAL_PRIVACY_PATH, LEGAL_PRIVACY_PATH_EN, SITE_NAME, render

router = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)
# Mounted twice by app.main: at the root (English) and under /de (German). The home page, which is "/" and
# "/de", is on `router` instead, because a prefix cannot make "/" into "/de".
pages = APIRouter(include_in_schema=False, default_response_class=HTMLResponse)


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


Db = Annotated[Session, Depends(get_session)]


def get_lang(request: Request) -> str:
    return i18n.lang_of(request.scope["path"])


Lang = Annotated[str, Depends(get_lang)]


def get_route(path: str, on: APIRouter = router):
    """A page that also answers HEAD, which monitors and link checkers use."""
    return on.api_route(path, methods=["GET", "HEAD"])


def page_route(path: str):
    return get_route(path, pages)


@dataclass(frozen=True)
class _Site:
    """The single texts in the page's language, and the name and role used to build default titles."""

    slots: translation.Slots

    @property
    def name(self) -> str:
        return self.slots.get("name", "").strip() or SITE_NAME

    @property
    def role(self) -> str:
        return self.slots.get("role", "").strip()

    @property
    def name_and_role(self) -> str:
        return f"{self.name}, {self.role}" if self.role else self.name


def _slots(request: Request, db: Session, lang: str) -> tuple[dict[str, str], _Site]:
    """The stored single texts, and the same as this page shows them."""
    media_dir = request.app.state.settings.media_dir
    # A picture whose file is gone (a restore without the volume) is treated as not set.
    stored = {
        key: value
        for key, value in content.get_slots(db).items()
        if not (key in slots.IMAGE_KEYS and media.is_missing(media_dir, value))
    }
    return stored, _Site(translation.slot_view(stored, lang))


def _page(
    request: Request,
    lang: str,
    site: _Site,
    template: str,
    *,
    page: str,
    title: str,
    description: str,
    gaps: list[str],
    german_page: bool = True,
    **context,
) -> HTMLResponse:
    """`title` and `description` are the defaults; content slots can override them.

    `gaps` lists what the German version of this page would show in English. While it is not empty the German
    page is not indexed and the pages do not point at each other; `german_page` is False when there is no
    German version at all (a project that is not translated yet).
    """
    site_url = request.app.state.settings.site_url
    path_en = i18n.without_prefix(request.scope["path"])
    both = german_page and not gaps
    alternates = (
        {
            "en": site_url + path_en,
            "de": site_url + i18n.with_prefix(path_en, "de"),
            "x-default": site_url + path_en,
        }
        if both
        else {}
    )
    meta = build_meta(
        site.slots,
        site_url=site_url,
        path=request.url.path,
        page=page,
        title=title,
        description=description,
        name=site.name,
        role=site.role,
        lang=lang,
        alternates=alternates,
        noindex=lang == "de" and bool(gaps),
    )
    # Where the language switch leads: the same page, or the project list if there is no German project page.
    german = i18n.with_prefix(path_en if german_page else "/projects", "de")
    return render(
        request,
        template,
        {
            "slots": site.slots,
            "site_name": site.name,
            "meta": meta,
            "switch": {"en": path_en, "de": german},
            # Production hides empty sections; elsewhere they are marked so the gap is visible.
            "show_placeholders": request.app.state.settings.app_env != "production",
            **context,
        },
    )


def _case_studies(projects) -> set[str]:
    return {p.slug for p in projects if content.has_case_study(p)}


@dataclass(frozen=True)
class PageEntry:
    path: str  # the English address
    german: str | None  # the German address, if the German page exists
    complete: bool  # the German page needs no English text, so it is published and linked


def site_pages(db: Session) -> list[PageEntry]:
    """Every page a visitor can reach, as listed in the sitemap and checked before a release."""
    stored = content.get_slots(db)
    projects = content.get_projects(db)
    experience, education = content.get_experience(db), content.get_education(db)
    gaps = {
        "home": translation.page_gaps("home", stored, projects=projects),
        "about": translation.page_gaps("about", stored, experience=experience, education=education),
        "projects": translation.page_gaps("projects", stored, projects=projects),
        "contact": translation.page_gaps("contact", stored),
    }
    german = {"home": "/de", "about": "/de/about", "projects": "/de/projects", "contact": "/de/contact"}
    paths = {"home": "/", "about": "/about", "projects": "/projects", "contact": "/contact"}
    entries = [PageEntry(paths[name], german[name], not gaps[name]) for name in paths]
    for project in projects:
        if content.has_case_study(project):
            exists = translation.status(project) != "pending"
            missing = translation.page_gaps("project", stored, project=project)
            address = f"/projects/{project.slug}"
            entries.append(PageEntry(address, f"/de{address}" if exists else None, exists and not missing))
    return entries


@get_route("/")
@get_route("/de")
def home(request: Request, db: Db, lang: Lang):
    stored, site = _slots(request, db, lang)
    everything = content.get_projects(db)
    items = translation.visible(everything, lang)
    case_studies = _case_studies(everything)
    offers = i18n.t(lang, "seo.home.projects_and_cases") if any(p.slug in case_studies for p in items) else ""
    if offers:
        description = offers.format(name_role=site.name_and_role)
    else:
        key = "seo.home.projects" if items else "seo.home.plain"
        description = i18n.t(lang, key, name_role=site.name_and_role)
    return _page(
        request,
        lang,
        site,
        "pages/home.html",
        page="home",
        title=" | ".join(part for part in (site.name, site.role) if part),
        description=description,
        gaps=translation.page_gaps("home", stored, projects=everything),
        projects=items,
        case_studies=case_studies,
    )


@page_route("/about")
def about(request: Request, db: Db, lang: Lang):
    stored, site = _slots(request, db, lang)
    raw_experience, raw_education = content.get_experience(db), content.get_education(db)
    skill_groups = content.get_skill_groups(db, lang)
    experience = translation.visible(raw_experience, lang)
    education = translation.visible(raw_education, lang)
    certifications = translation.visible(content.get_certifications(db), lang)
    parts = [
        i18n.t(lang, f"seo.about.{name}")
        for name, items in (
            ("skills", skill_groups),
            ("experience", experience),
            ("education", education),
            ("certifications", certifications),
        )
        if items
    ]
    joiner = i18n.t(lang, "seo.about.and")
    listed = ", ".join(parts[:-1]) + joiner + parts[-1] if len(parts) > 1 else "".join(parts)
    description = (
        i18n.t(lang, "seo.about.parts", name_role=site.name_and_role, parts=listed)
        if listed
        else i18n.t(lang, "seo.about.plain", name_role=site.name_and_role)
    )
    return _page(
        request,
        lang,
        site,
        "pages/about.html",
        page="about",
        title=i18n.t(lang, "seo.about.title", name=site.name),
        description=description,
        gaps=translation.page_gaps("about", stored, experience=raw_experience, education=raw_education),
        skill_groups=skill_groups,
        experience=experience,
        education=education,
        certifications=certifications,
    )


@page_route("/projects")
def projects(request: Request, db: Db, lang: Lang):
    stored, site = _slots(request, db, lang)
    everything = content.get_projects(db)
    items = translation.visible(everything, lang)
    case_studies = _case_studies(everything)
    cases = any(p.slug in case_studies for p in items)
    key = "seo.projects.cases" if cases else "seo.projects.plain"
    return _page(
        request,
        lang,
        site,
        "pages/projects.html",
        page="projects",
        title=i18n.t(lang, "seo.projects.title", name=site.name),
        description=i18n.t(lang, key, name=site.name),
        gaps=translation.page_gaps("projects", stored, projects=everything),
        projects=items,
        case_studies=case_studies,
    )


@page_route("/projects/{slug}")
def project(request: Request, db: Db, lang: Lang, slug: str):
    # /projects/<slug>/demo is reserved for the interactive demos of a later phase.
    original = content.get_project(db, slug) if re.fullmatch(KEY_PATTERN, slug) else None
    if original is None or not content.has_case_study(original):
        raise HTTPException(status_code=404)
    item = translation.view(original, lang)
    if item is None:  # not translated yet: there is no German page
        raise HTTPException(status_code=404)
    stored, site = _slots(request, db, lang)
    fallback = getattr(item, "fallback", frozenset())
    sections = [
        (field, getattr(item, field), field in fallback)
        for field, _ in content.CASE_STUDY_SECTIONS
        if getattr(original, field).strip()
    ]
    return _page(
        request,
        lang,
        site,
        "pages/project.html",
        page=f"project_{original.slug}",
        title=f"{item.title} | {site.name}",
        description=item.summary,
        gaps=translation.page_gaps("project", stored, project=original),
        german_page=translation.status(original) != "pending",
        project=item,
        sections=sections,
    )


@page_route("/contact")
def contact(request: Request, db: Db, lang: Lang):
    stored, site = _slots(request, db, lang)
    return _page(
        request,
        lang,
        site,
        "pages/contact.html",
        page="contact",
        title=i18n.t(lang, "seo.contact.title", name=site.name),
        description=i18n.t(lang, "seo.contact.description", name_role=site.name_and_role),
        gaps=translation.page_gaps("contact", stored),
    )


@get_route("/media/{name}")
def media_file(request: Request, name: str):
    path = media.path_of(request.app.state.settings.media_dir, media.URL_PREFIX + name)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/jpeg")


@get_route("/privacy")
def privacy() -> RedirectResponse:
    """The legal pages are served in front of the app (Infra's Caddy); the old address leads to English."""
    return RedirectResponse(LEGAL_PRIVACY_PATH_EN, status_code=308)


@get_route("/de/impressum")
def german_imprint() -> RedirectResponse:
    """The German legal pages stay at the original addresses; English has its own (decision 0012)."""
    return RedirectResponse(LEGAL_IMPRINT_PATH, status_code=308)


@get_route("/de/datenschutz")
def german_privacy() -> RedirectResponse:
    return RedirectResponse(LEGAL_PRIVACY_PATH, status_code=308)


@get_route("/robots.txt")
def robots(request: Request):
    site_url = request.app.state.settings.site_url
    return PlainTextResponse(f"User-agent: *\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n")


@get_route("/sitemap.xml")
def sitemap(request: Request, db: Db):
    site_url = request.app.state.settings.site_url
    urls = ""
    for entry in site_pages(db):
        pair = ""
        addresses = [entry.path]
        if entry.german and entry.complete:
            # Both languages are listed, each pointing at the other and at itself.
            alternates = {"en": entry.path, "de": entry.german, "x-default": entry.path}
            pair = "".join(
                f'    <xhtml:link rel="alternate" hreflang="{lang}" href="{escape(site_url + path)}"/>\n'
                for lang, path in alternates.items()
            )
            addresses.append(entry.german)
        urls += "".join(
            f"  <url>\n    <loc>{escape(site_url + a)}</loc>\n{pair}  </url>\n" for a in addresses
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        f"{urls}</urlset>\n"
    )
    return Response(xml, media_type="application/xml")
