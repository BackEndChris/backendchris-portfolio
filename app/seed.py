"""Load public site content from content/seed.yaml.

    python -m app.seed apply          # add missing content; never changes existing rows
    python -m app.seed replace --yes  # overwrite the items named in the file, only the fields it states
    python -m app.seed replace --yes --only project:pokemon   # just that item (repeatable)

Whether the content is fit for a public release is checked separately: python -m app.release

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
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app import models
from app.config import get_settings
from app.db import create_db_engine

DEFAULT_SEED_FILE = Path(__file__).resolve().parent.parent / "content" / "seed.yaml"
_LOCK_ID = 4207001  # arbitrary; stops two seed runs from interleaving

Key = Annotated[str, StringConstraints(pattern=models.KEY_PATTERN, max_length=64)]
SlotKey = Annotated[str, StringConstraints(pattern=models.KEY_PATTERN, max_length=128)]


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
    content_slots: dict[SlotKey, str] = Field(default_factory=dict)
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


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects a repeated key; YAML would otherwise silently keep only the last one."""

    def construct_mapping(self, node, deep=False):
        seen = []
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                continue
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"duplicate key {key!r}", key_node.start_mark
                )
            seen.append(key)
        return super().construct_mapping(node, deep)


def load_seed_file(path: Path) -> SeedFile:
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)  # a SafeLoader subclass
    return SeedFile.model_validate(data or {})


@dataclass(frozen=True)
class _Entry:
    entity: str
    key: str
    model: type[models.Base]
    values: dict  # a new row
    changes: dict  # what `replace` writes to an existing row: only what the file states
    lookup: tuple[dict, ...]  # column filters identifying an existing row, tried in order


def _entries(seed: SeedFile) -> Iterator[_Entry]:
    for key, value in seed.content_slots.items():
        values = {"key": key, "value": value}
        yield _Entry("content_slot", key, models.ContentSlot, values, values, ({"key": key},))
    for entity, model, items in (
        ("skill", models.Skill, seed.skills),
        ("experience", models.Experience, seed.experience),
        ("education", models.Education, seed.education),
    ):
        for item in items:
            identity = {"seed_key": item.key}
            lookup = (identity,)
            if entity == "skill":  # a skill added by hand under the same name is the same skill
                lookup += ({"category": item.category, "name": item.name},)
            yield _Entry(
                entity,
                item.key,
                model,
                item.model_dump(exclude={"key"}) | identity,
                item.model_dump(exclude={"key"}, exclude_unset=True) | identity,
                lookup,
            )
    for item in seed.projects:
        yield _Entry(
            "project",
            item.slug,
            models.Project,
            item.model_dump(),
            item.model_dump(exclude_unset=True),
            ({"slug": item.slug},),
        )


def _find(session: Session, entry: _Entry) -> models.Base | None:
    for filters in entry.lookup:
        row = session.scalars(select(entry.model).filter_by(**filters)).first()
        if row is not None:
            return row
    return None


def run_seed(
    engine: Engine, seed: SeedFile, *, replace: bool = False, only: set[str] | None = None
) -> SeedResult:
    """`only` limits the run to items labelled "entity:key", such as "project:pokemon"."""
    entries = list(_entries(seed))
    if only:
        unknown = sorted(only - {f"{e.entity}:{e.key}" for e in entries})
        if unknown:
            raise ValueError(f"not in the seed file: {', '.join(unknown)}")
        entries = [e for e in entries if f"{e.entity}:{e.key}" in only]
    result = SeedResult()
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": _LOCK_ID})
        for entry in entries:
            label = f"{entry.entity}:{entry.key}"
            handled = session.get(models.SeedRecord, (entry.entity, entry.key))
            row = _find(session, entry)
            if row is None and (replace or handled is None):
                session.add(entry.model(**entry.values))
                result.inserted.append(label)
            elif row is not None and replace:
                for column, value in entry.changes.items():
                    setattr(row, column, value)
                result.replaced.append(label)
            else:
                result.kept.append(label)
            if handled is None:
                session.add(models.SeedRecord(entity=entry.entity, key=entry.key))
            session.flush()  # surface constraint errors at the offending item
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.seed", description="Load site content.")
    parser.add_argument("command", choices=["apply", "replace"])
    parser.add_argument("--file", type=Path, default=DEFAULT_SEED_FILE)
    parser.add_argument("--yes", action="store_true", help="confirm that replace may overwrite edits")
    parser.add_argument("--only", action="append", help="limit to one item, e.g. project:pokemon")
    args = parser.parse_args(argv)

    if args.command == "replace" and not args.yes:
        print("Refusing: 'replace' overwrites edited content. Re-run with --yes to confirm.", file=sys.stderr)
        return 2

    settings = get_settings()
    engine = create_db_engine(settings.database_url.get_secret_value(), settings.db_connect_timeout_seconds)
    try:
        try:
            result = run_seed(
                engine,
                load_seed_file(args.file),
                replace=args.command == "replace",
                only=set(args.only or []),
            )
        except (ValueError, yaml.YAMLError) as error:  # invalid file or unknown --only item
            print(error, file=sys.stderr)
            return 2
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
