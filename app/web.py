"""Template environment shared by the public pages and the error pages."""

import hashlib
import re
from datetime import date
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR.parent / "assets"
# The canonical legal pages are served in front of the app by the reverse proxy, never by this app
# (docs/decisions/0006-legal-pages.md). The footer links to both; /privacy redirects to the privacy notice.
LEGAL_IMPRINT_PATH = "/impressum"
LEGAL_PRIVACY_PATH = "/datenschutz"
SITE_NAME = "BackEndChris"  # fallback for pages that must render without the database

templates = Jinja2Templates(directory=APP_DIR / "templates")


def paragraphs(text: str) -> list[str]:
    """Split on blank lines. The template escapes each part, so stored text can never inject HTML."""
    return [part.strip() for part in re.split(r"\n\s*\n", text.replace("\r\n", "\n")) if part.strip()]


def is_web_url(value: str | None) -> bool:
    """Only https links are made clickable; anything else is shown as plain text."""
    return bool(value) and value.startswith("https://") and not any(c.isspace() for c in value)


def is_email(value: str | None) -> bool:
    return bool(value) and re.fullmatch(r"[^\s@\[\]<>]+@[^\s@\[\]<>]+\.[A-Za-z]{2,}", value) is not None


def items_list(text: str) -> list[str]:
    """A comma-separated field, such as a project's stack, as separate items."""
    return [item.strip() for item in text.split(",") if item.strip()]


def current_year() -> int:
    return date.today().year


def month_year(value) -> str:
    return value.strftime("%b %Y")


def asset_version() -> str:
    """Content hash used in the stylesheet URL, so browsers fetch a new file after a rebuild."""
    stylesheet = ASSETS_DIR / "site.css"
    return hashlib.sha256(stylesheet.read_bytes()).hexdigest()[:12] if stylesheet.exists() else "dev"


templates.env.filters.update(paragraphs=paragraphs, month_year=month_year, items_list=items_list)
templates.env.tests.update(web_url=is_web_url, email_address=is_email)
templates.env.globals.update(
    site_name=SITE_NAME,
    asset_version=asset_version(),
    current_year=current_year,
    legal_imprint_path=LEGAL_IMPRINT_PATH,
    legal_privacy_path=LEGAL_PRIVACY_PATH,
)


def render(request: Request, name: str, context: dict | None = None, status_code: int = 200) -> HTMLResponse:
    return templates.TemplateResponse(request, name, context or {}, status_code=status_code)
