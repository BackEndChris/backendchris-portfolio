"""German content: which texts exist in both languages and what the German site shows when one is missing.

The rules (docs/decisions/0009-bilingual-site.md). English is the source: nothing exists in German that
does not exist in English, and a text written only in German is never shown.

- A text is *missing* in German when the English one is not empty and the German one is.
- An entry (a project, a job, ...) with no German text at all is *pending*: the German site leaves it out,
  as if it had not been added yet, and the English site shows it. A new English entry therefore never
  changes the German pages that are already published.
- An entry with some German text is *partial*: the missing texts are shown in English, marked lang="en",
  and the German page that shows them is not indexed and is left out of hreflang and the sitemap until it
  is complete. Required single texts (role, headline, introduction, biography) are treated the same way.
- Optional overrides (a project's title, search titles and descriptions) never count as missing.
- The release check wants everything complete: nothing pending, nothing missing.
"""

from dataclasses import dataclass
from types import SimpleNamespace

from sqlalchemy import inspect

from app import models
from app.services import content


@dataclass(frozen=True)
class Text:
    en: str
    de: str
    required: bool = True  # False: an optional German version of a name or title


def _case_study() -> tuple[Text, ...]:
    return tuple(Text(field, f"{field}_de") for field, _ in content.CASE_STUDY_SECTIONS)


ENTITIES: dict[type, tuple[Text, ...]] = {
    models.Project: (
        Text("title", "title_de", required=False),
        Text("summary", "summary_de"),
        *_case_study(),
    ),
    models.Experience: (Text("title", "title_de"), Text("description", "description_de")),
    models.Education: (Text("title", "title_de"),),
    models.Certification: (Text("title", "title_de", required=False),),
    models.Skill: (Text("category", "category_de"),),
}
# Single texts. True: shown in English, marked, when missing. False: left out of the German page.
SLOT_TEXTS = {"role": True, "headline": True, "intro": True, "bio": True, "projects_intro": False}


def _text(obj, name: str) -> str:
    return (getattr(obj, name, "") or "").strip()


def _required(obj) -> list[Text]:
    return [t for t in ENTITIES[type(obj)] if t.required and _text(obj, t.en)]


def gaps(obj, only: tuple[str, ...] | None = None) -> list[str]:
    """Names of the English texts that have no German text (for a pending entry: none, it is left out)."""
    if status(obj) == "pending":
        return []
    return [t.en for t in _required(obj) if not _text(obj, t.de) and (only is None or t.en in only)]


def status(obj) -> str:
    """'complete', 'partial' or 'pending'."""
    required = _required(obj)
    if not required:
        return "complete"
    written = [t for t in required if _text(obj, t.de)]
    if len(written) == len(required):
        return "complete"
    optional_written = any(_text(obj, t.de) for t in ENTITIES[type(obj)] if not t.required)
    return "partial" if written or optional_written else "pending"


_COLUMNS: dict[type, list[str]] = {}


def view(obj, lang: str):
    """What a page shows: the object in English; in German a copy with the German texts (None: pending)."""
    if lang == "en":
        return obj
    state = status(obj)
    if state == "pending":
        return None
    model = type(obj)
    if model not in _COLUMNS:
        _COLUMNS[model] = [attr.key for attr in inspect(model).mapper.column_attrs]
    shown = SimpleNamespace(**{name: getattr(obj, name) for name in _COLUMNS[model]})
    missing = set(gaps(obj))
    for text in ENTITIES[model]:
        german = _text(obj, text.de)
        if german:
            setattr(shown, text.en, german)
    shown.fallback = frozenset(missing)
    shown.original = obj
    return shown


def visible(items, lang: str) -> list:
    """The entries the page shows: all in English, the ones with German text in German."""
    shown = [view(item, lang) for item in items]
    return [item for item in shown if item is not None]


class Slots(dict):
    """The single texts as a page sees them, and the ones that fell back to English."""

    fallback: frozenset = frozenset()


def _is_search_text(key: str) -> bool:
    return key.startswith("seo_") and key.endswith(("_title", "_description"))


def slot_view(slots: dict[str, str], lang: str) -> Slots:
    shown = Slots(slots)
    if lang == "en":
        return shown
    # Search texts: only German ones count. Without one, the page gets a built-in German title.
    shown = Slots({key: value for key, value in slots.items() if not key.endswith("_de")})
    for key in list(shown):
        if _is_search_text(key):
            shown[key] = ""
    for key, value in slots.items():
        if key.endswith("_de") and _is_search_text(key[:-3]):
            shown[key[:-3]] = value
    fallback = set()
    for key, required in SLOT_TEXTS.items():
        english, german = slots.get(key, "").strip(), slots.get(f"{key}_de", "").strip()
        shown.pop(key, None)
        if german:
            shown[key] = german
        elif english and required:
            shown[key] = english
            fallback.add(key)
    shown.fallback = frozenset(fallback)
    return shown


def slot_gaps(slots: dict[str, str], keys=tuple(SLOT_TEXTS)) -> list[str]:
    return [
        key
        for key in keys
        if slots.get(key, "").strip() and not slots.get(f"{key}_de", "").strip()
    ]  # fmt: skip


def page_gaps(
    page: str, slots: dict[str, str], *, projects=(), project=None, experience=(), education=()
) -> list[str]:
    """What the German version of a page would have to show in English. Empty: it can be published."""
    found = [f"slot:{key}" for key in slot_gaps(slots, ("role",))]  # the footer, on every page
    if page == "home":
        found += [f"slot:{key}" for key in slot_gaps(slots, ("headline", "intro"))]
        found += [f"project:{p.slug}.{name}" for p in projects for name in gaps(p, ("summary",))]
    elif page == "about":
        found += [f"slot:{key}" for key in slot_gaps(slots, ("bio",))]
        found += [f"experience:{e.id}.{name}" for e in experience for name in gaps(e)]
        found += [f"education:{e.id}.{name}" for e in education for name in gaps(e)]
    elif page == "projects":
        found += [f"project:{p.slug}.{name}" for p in projects for name in gaps(p, ("summary",))]
    elif page == "project":
        found += [f"project:{project.slug}.{name}" for name in gaps(project)]
    return found


def identity(obj) -> str:
    model = type(obj).__name__.lower()
    return f"{model}:{obj.slug}" if isinstance(obj, models.Project) else f"{model}:{obj.id}"


def release_problems(slots: dict[str, str], entries) -> list[str]:
    """Everything that is not yet in German, for the release check."""
    problems = [f"missing German text: content slot {key}" for key in slot_gaps(slots)]
    skills = [obj for obj in entries if isinstance(obj, models.Skill)]
    for category in sorted({s.category for s in skills}):
        group = [s for s in skills if s.category == category]
        if not content.german_category(group):
            problems.append(f"missing German text: skill category '{category}'")
    for obj in entries:
        if isinstance(obj, models.Skill):
            continue
        state = status(obj)
        if state == "pending":
            problems.append(f"no German text yet: {identity(obj)}")
        elif state == "partial":
            problems += [f"missing German text: {identity(obj)} {name}" for name in gaps(obj)]
    return problems
