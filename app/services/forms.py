"""Editable fields and their validation. The database constraints are the last line, not the message."""

import re
from dataclasses import dataclass, replace
from datetime import date

from app.models import KEY_PATTERN
from app.web import is_email, is_web_url, is_youtube_url

MAX_SORT_ORDER = 10_000


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    kind: str = "line"  # line, text, url, youtube, email, date, number, slug
    required: bool = False
    max_length: int = 200
    help: str = ""
    translate: bool = False  # the panel offers a German version beside it (milestone L5)
    de_help: str = ""  # what the German version's hint says; the default is below
    lang: str = ""  # "de" on the German version


GERMAN_HELP = "German version. Empty means it is not translated yet."


def bilingual(fields: tuple[Field, ...]) -> tuple[Field, ...]:
    """Each translatable field followed by its German version, stored beside it, never in its place."""
    expanded = []
    for field in fields:
        if not field.translate:
            expanded.append(field)
            continue
        expanded.append(replace(field, label=f"{field.label} (English)"))
        expanded.append(
            replace(
                field,
                name=f"{field.name}_de",
                label=f"{field.label} (German)",
                required=False,
                help=field.de_help or GERMAN_HELP,
                translate=False,
                lang="de",
            )
        )
    return tuple(expanded)


def _clean(field: Field, raw: str):
    """The value to store, or a ValueError whose message is shown beside the field."""
    value = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
    if "\x00" in value:
        raise ValueError("Contains a character that cannot be stored.")
    if not value:
        if field.required:
            raise ValueError("This field is required.")
        if field.kind == "number":
            return 0
        return None if field.kind in ("url", "youtube", "date") else ""
    if len(value) > field.max_length:
        raise ValueError(f"Use at most {field.max_length} characters.")
    if field.kind != "text" and "\n" in value:
        raise ValueError("Use a single line.")
    if field.kind == "url" and not is_web_url(value):
        raise ValueError("Use a full address starting with https://")
    if field.kind == "youtube" and not is_youtube_url(value):
        raise ValueError(
            "Use a full YouTube address starting with https://www.youtube.com/ or https://youtu.be/"
        )
    if field.kind == "email" and not is_email(value):
        raise ValueError("That is not an email address.")
    if field.kind == "slug" and (not re.fullmatch(KEY_PATTERN, value) or value == "new"):
        raise ValueError("Use lower-case letters, digits and single hyphens.")
    if field.kind == "date":
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise ValueError("Use a date as YYYY-MM-DD.") from None
    if field.kind == "number":
        if not re.fullmatch(r"[0-9]{1,5}", value) or int(value) > MAX_SORT_ORDER:
            raise ValueError(f"Use a whole number from 0 to {MAX_SORT_ORDER}.")
        return int(value)
    return value


def validate(fields: tuple[Field, ...], form: dict[str, str]) -> tuple[dict, dict[str, str]]:
    values, errors = {}, {}
    for field in fields:
        try:
            values[field.name] = _clean(field, form.get(field.name, ""))
        except ValueError as error:
            errors[field.name] = str(error)
    return values, errors
