"""Template environment shared by the public pages and the error pages."""

import hashlib
import re
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR.parent / "assets"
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


def month_year(value) -> str:
    return value.strftime("%b %Y")


def asset_version() -> str:
    """Content hash used in the stylesheet URL, so browsers fetch a new file after a rebuild."""
    stylesheet = ASSETS_DIR / "site.css"
    return hashlib.sha256(stylesheet.read_bytes()).hexdigest()[:12] if stylesheet.exists() else "dev"


templates.env.filters.update(paragraphs=paragraphs, month_year=month_year)
templates.env.tests.update(web_url=is_web_url, email_address=is_email)
templates.env.globals.update(site_name=SITE_NAME, asset_version=asset_version())


def render(request: Request, name: str, context: dict | None = None, status_code: int = 200) -> HTMLResponse:
    return templates.TemplateResponse(request, name, context or {}, status_code=status_code)
