"""Load public site content from content/seed.yaml.

    python -m app.seed apply               # add missing content; never changes existing rows
    python -m app.seed replace --yes       # overwrite rows named in the file with the file's values
    python -m app.seed check-placeholders  # exit 1 while [PLACEHOLDER] text is in the database

`apply` is safe to repeat. Every item it has handled is remembered in `seed_record`, so content edited
later stays edited and content deleted later is not recreated. Neither command ever deletes rows, and
rows that are not named in the file are never touched. Each run is one transaction: all or nothing.
"""

import argparse
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import Engine, String, Text, select, text
from sqlalchemy.orm import Session

from app import models
from app.config import get_settings
from app.db import create_db_engine

DEFAULT_SEED_FILE = Path(__file__).resolve().parent.parent / "content" / "seed.yaml"
PLACEHOLDER_MARKER = "[PLACEHOLDER]"
_LOCK_ID = 4207001  # arbitrary; stops two seed runs from interleaving

Key = Annotated[str, StringConstraints(pattern=models.KEY_PATTERN, max_length=64)]


class _Item(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelled field is an error, not silently ignored


class SkillItem(_Item):
    key: Key
    name: str
    category: str
    sort_order: int = 0


class ExperienceItem(_Item):
    key: Key
    title: str
    org: str
    start_date: date
    end_date: date | None = None
    description: str = ""
    sort_order: int = 0


class EducationItem(_Item):
    key: Key
    title: str
    school: str
    start_date: date
    end_date: date | None = None
    sort_order: int = 0


class ProjectItem(_Item):
    slug: Key
    title: str
    summary: str
    stack: str = ""
    problem: str = ""
    architecture: str = ""
    decisions: str = ""
    challenges: str = ""
    trade_offs: str = ""
    testing: str = ""
    lessons: str = ""
    github_url: str | None = None
    demo_path: str | None = None
    docs_url: str | None = None
    external_url: str | None = None
    image: str | None = None
    sort_order: int = 0


class SeedFile(_Item):
    content_slots: dict[Key, str] = Field(default_factory=dict)
    skills: list[SkillItem] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)

    @field_validator("skills", "experience", "education", "projects")
    @classmethod
    def _unique_keys(cls, items: list) -> list:
        keys = [getattr(i, "key", None) or i.slug for i in items]
        duplicates = sorted({k for k in keys if keys.count(k) > 1})
        if duplicates:
            raise ValueError(f"duplicate keys: {', '.join(duplicates)}")
        return items


@dataclass
class SeedResult:
    inserted: list[str] = field(default_factory=list)
    replaced: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)  # existing or previously seeded; left alone


def load_seed_file(path: Path) -> SeedFile:
    return SeedFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})


@dataclass(frozen=True)
class _Entry:
    entity: str
    key: str
    model: type[models.Base]
    values: dict
    lookup: tuple[dict, ...]  # column filters identifying an existing row, tried in order


def _entries(seed: SeedFile) -> Iterator[_Entry]:
    for key, value in seed.content_slots.items():
        yield _Entry("content_slot", key, models.ContentSlot, {"key": key, "value": value}, ({"key": key},))
    for item in seed.skills:
        values = item.model_dump(exclude={"key"}) | {"seed_key": item.key}
        lookup = ({"seed_key": item.key}, {"category": item.category, "name": item.name})
        yield _Entry("skill", item.key, models.Skill, values, lookup)
    for entity, model, items in (
        ("experience", models.Experience, seed.experience),
        ("education", models.Education, seed.education),
    ):
        for item in items:
            values = item.model_dump(exclude={"key"}) | {"seed_key": item.key}
            yield _Entry(entity, item.key, model, values, ({"seed_key": item.key},))
    for item in seed.projects:
        yield _Entry("project", item.slug, models.Project, item.model_dump(), ({"slug": item.slug},))


def _find(session: Session, entry: _Entry) -> models.Base | None:
    for filters in entry.lookup:
        row = session.scalars(select(entry.model).filter_by(**filters)).first()
        if row is not None:
            return row
    return None


def run_seed(engine: Engine, seed: SeedFile, *, replace: bool = False) -> SeedResult:
    result = SeedResult()
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": _LOCK_ID})
        for entry in _entries(seed):
            label = f"{entry.entity}:{entry.key}"
            handled = session.get(models.SeedRecord, (entry.entity, entry.key))
            row = _find(session, entry)
            if row is None and (replace or handled is None):
                session.add(entry.model(**entry.values))
                result.inserted.append(label)
            elif row is not None and replace:
                for column, value in entry.values.items():
                    setattr(row, column, value)
                result.replaced.append(label)
            else:
                result.kept.append(label)
            if handled is None:
                session.add(models.SeedRecord(entity=entry.entity, key=entry.key))
            session.flush()  # surface constraint errors at the offending item
    return result


def find_placeholders(engine: Engine) -> list[str]:
    """Return 'table.column (primary key)' for every text value containing the placeholder marker."""
    found: list[str] = []
    with Session(engine) as session:
        for mapper in models.Base.registry.mappers:
            model = mapper.class_
            columns = [c.key for c in mapper.columns if isinstance(c.type, (String, Text))]
            for row in session.scalars(select(model)):
                identity = ",".join(str(v) for v in mapper.primary_key_from_instance(row))
                found += [
                    f"{model.__tablename__}.{c} ({identity})"
                    for c in columns
                    if PLACEHOLDER_MARKER in (getattr(row, c) or "")
                ]
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.seed", description="Load site content.")
    parser.add_argument("command", choices=["apply", "replace", "check-placeholders"])
    parser.add_argument("--file", type=Path, default=DEFAULT_SEED_FILE)
    parser.add_argument("--yes", action="store_true", help="confirm that replace may overwrite edits")
    args = parser.parse_args(argv)

    if args.command == "replace" and not args.yes:
        print("Refusing: 'replace' overwrites edited content. Re-run with --yes to confirm.", file=sys.stderr)
        return 2

    settings = get_settings()
    engine = create_db_engine(settings.database_url, settings.db_connect_timeout_seconds)
    try:
        if args.command == "check-placeholders":
            found = find_placeholders(engine)
            for line in found:
                print(line)
            print(f"{len(found)} placeholder value(s) found")
            return 1 if found else 0
        result = run_seed(engine, load_seed_file(args.file), replace=args.command == "replace")
        print(
            f"inserted: {len(result.inserted)}, replaced: {len(result.replaced)}, "
            f"left unchanged: {len(result.kept)}"
        )
        for label in result.replaced:
            print(f"  replaced {label}")
        return 0
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
