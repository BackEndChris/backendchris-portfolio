"""Is the site fit for a public release?

    python -m app.release    # exit 1 and list every reason why not

It renders each public page exactly as production would and also checks the stored content, because a
placeholder can come from a template as well as from the database. It changes nothing. Passing is
necessary, not sufficient: docs/phase-1.md lists the checks only the owner can make, including the legal
pages, which the reverse proxy serves and this check cannot see.
"""

import asyncio
import sys

from fastapi import FastAPI
from sqlalchemy import Engine, String, Text, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import models
from app.config import Settings, get_settings
from app.main import create_app
from app.routers.public import site_pages
from app.services import auth, content, media, slots, translation
from app.web import is_email

PLACEHOLDER_MARKER = "[PLACEHOLDER]"
# Everything else (photo, experience, education, skills, profile links) may be left out: production hides
# an empty section instead of showing a placeholder.
REQUIRED_SLOTS = slots.REQUIRED
EMAIL_SLOTS = ("contact_email",)


def find_placeholders(engine: Engine) -> list[str]:
    """Return 'table.column (primary key)' for every text value containing the placeholder marker."""
    found: list[str] = []
    with Session(engine) as session:
        # Left-over slots no page reads (for example the former privacy facts) cannot be shown or edited.
        shown = slots.used_keys(content.get_projects(session))
        for mapper in models.Base.registry.mappers:
            model = mapper.class_
            columns = [c.key for c in mapper.columns if isinstance(c.type, (String, Text))]
            for row in session.scalars(select(model)):
                if model is models.ContentSlot and row.key not in shown:
                    continue
                identity = ",".join(str(v) for v in mapper.primary_key_from_instance(row))
                found += [
                    f"{model.__tablename__}.{c} ({identity})"
                    for c in columns
                    if PLACEHOLDER_MARKER in (getattr(row, c) or "")
                ]
    return sorted(found)


async def _get(app: FastAPI, path: str) -> tuple[int, str]:
    """One in-process GET request; no server and no HTTP client dependency needed."""
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"release-check")],
        "client": ("127.0.0.1", 0),
        "server": ("release-check", 80),
    }
    sent: list[dict] = []

    async def receive() -> dict:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict) -> None:
        sent.append(message)

    await app(scope, receive, send)
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return sent[0]["status"], body.decode()


def check_release(settings: Settings) -> list[str]:
    app = create_app(settings.model_copy(update={"app_env": "production"}))
    engine = app.state.engine
    try:
        with Session(engine) as session:
            content_slots = content.get_slots(session)
            projects = content.get_projects(session)
            pages = site_pages(session)
            entries = [
                *projects,
                *session.scalars(select(models.Skill)),
                *content.get_experience(session),
                *content.get_education(session),
                *content.get_certifications(session),
            ]
            german = translation.release_problems(content_slots, entries)
            has_account = auth.get_account(session) is not None
        problems = [
            f"missing content slot: {key}" for key in REQUIRED_SLOTS if not content_slots.get(key, "").strip()
        ]
        problems += [
            f"content slot {key} is not an email address"
            for key in EMAIL_SLOTS
            if content_slots.get(key) and not is_email(content_slots[key])
        ]
        problems += [
            f"the picture in content slot {key} is missing from the media directory"
            for key in slots.IMAGE_KEYS
            if content_slots.get(key) and media.is_missing(settings.media_dir, content_slots[key])
        ]
        # Nothing goes public before the owner can manage it (decisions/0004).
        if settings.admin_secret_key is None:
            problems.append("the admin panel is off: ADMIN_SECRET_KEY is not set")
        if not has_account:
            problems.append("no admin account: run python -m app.admin setup")
        if not projects:
            problems.append("no projects")
        problems += german  # both languages are complete for a release (decision 0009)
        paths = [p for page in pages for p in (page.path, page.german) if p]
        for path in paths:
            status, body = asyncio.run(_get(app, path))
            if status != 200:
                problems.append(f"page {path} returns {status}")
            elif PLACEHOLDER_MARKER in body:
                problems.append(f"page {path} shows {PLACEHOLDER_MARKER}")
        problems += [f"placeholder value: {item}" for item in find_placeholders(engine)]
        return problems
    finally:
        engine.dispose()


def main() -> int:
    try:
        problems = check_release(get_settings())
    except SQLAlchemyError as error:
        print(f"Not ready for release: the database cannot be read ({type(error).__name__})", file=sys.stderr)
        return 1
    for line in problems:
        print(line)
    print(f"Not ready for release: {len(problems)} problem(s)" if problems else "Content checks passed")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
