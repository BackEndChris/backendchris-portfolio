"""Template environment shared by the public pages and the error pages."""

import hashlib
import re
from datetime import date
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from markupsafe import Markup

from app import i18n

APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR.parent / "assets"
# The legal pages are served in front of the app by the reverse proxy, never by this app
# (docs/decisions/0006-legal-pages.md, docs/decisions/0012-english-legal-pages.md). German pages at the
# original addresses, English pages at their own. The footer links to the pair of the page's language;
# /privacy redirects to the English privacy policy, /de/impressum and /de/datenschutz to the German pages.
LEGAL_IMPRINT_PATH = "/impressum"
LEGAL_PRIVACY_PATH = "/datenschutz"
LEGAL_NOTICE_PATH_EN = "/legal-notice"
LEGAL_PRIVACY_PATH_EN = "/privacy-policy"
LEGAL_PATHS = {
    "en": {"imprint": LEGAL_NOTICE_PATH_EN, "privacy": LEGAL_PRIVACY_PATH_EN},
    "de": {"imprint": LEGAL_IMPRINT_PATH, "privacy": LEGAL_PRIVACY_PATH},
}
SITE_NAME = "BackEndChris"  # fallback for pages that must render without the database

templates = Jinja2Templates(directory=APP_DIR / "templates")


def paragraphs(text: str) -> list[str]:
    """Split on blank lines. The template escapes each part, so stored text can never inject HTML."""
    return [part.strip() for part in re.split(r"\n\s*\n", text.replace("\r\n", "\n")) if part.strip()]


def is_web_url(value: str | None) -> bool:
    """Only https links are made clickable; anything else is shown as plain text."""
    return bool(value) and value.startswith("https://") and not any(c.isspace() for c in value)


YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"})


def is_youtube_url(value: str | None) -> bool:
    """An https address on exactly one of the YouTube hosts: no user name, no port, no look-alike host."""
    if not is_web_url(value) or "\\" in value or "@" in value or len(value) > 300:
        return False
    try:
        parts = urlsplit(value)
        return (
            parts.scheme == "https"
            and parts.hostname in YOUTUBE_HOSTS
            and parts.port is None
            and parts.path not in ("", "/")
        )
    except ValueError:
        return False


def is_email(value: str | None) -> bool:
    return bool(value) and re.fullmatch(r"[^\s@\[\]<>]+@[^\s@\[\]<>]+\.[A-Za-z]{2,}", value) is not None


def items_list(text: str) -> list[str]:
    """A comma-separated field, such as a project's stack, as separate items."""
    return [item.strip() for item in text.split(",") if item.strip()]


def current_year() -> int:
    return date.today().year


@pass_context
def month_year(context, value) -> str:
    return i18n.month_year(value, context.get("lang", "en"))


def is_fallback(shown, key: str) -> bool:
    return key in getattr(shown, "fallback", ())


def fallback_attr(shown, key: str) -> Markup:
    """' lang="en"' for a text that is shown in English on a German page, so screen readers pronounce it."""
    return Markup(' lang="en"') if key in getattr(shown, "fallback", ()) else Markup("")


def asset_version() -> str:
    """Content hash used in the stylesheet URL, so browsers fetch a new file after a rebuild."""
    stylesheet = ASSETS_DIR / "site.css"
    return hashlib.sha256(stylesheet.read_bytes()).hexdigest()[:12] if stylesheet.exists() else "dev"


templates.env.filters.update(paragraphs=paragraphs, month_year=month_year, items_list=items_list)
templates.env.tests.update(web_url=is_web_url, email_address=is_email, youtube_url=is_youtube_url)
templates.env.globals.update(
    site_name=SITE_NAME,
    asset_version=asset_version(),
    current_year=current_year,
    legal_paths=LEGAL_PATHS,
)


def render(request: Request, name: str, context: dict | None = None, status_code: int = 200) -> HTMLResponse:
    """The admin panel is English only; every other page follows the language in its address."""
    path = request.scope["path"]
    lang = "en" if name.startswith("admin/") else i18n.lang_of(path)
    language = {
        "lang": lang,
        "t": partial(i18n.t, lang),
        "u": lambda address: i18n.with_prefix(address, lang),  # an address in this page's language
        "path_en": i18n.without_prefix(path),
        "fl": fallback_attr,
        "fb": is_fallback,
    }
    response = templates.TemplateResponse(request, name, language | (context or {}), status_code=status_code)
    if not name.startswith("admin/"):
        response.headers["Content-Language"] = lang
    return response
