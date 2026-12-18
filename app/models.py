"""Content tables for the public pages. CV-request tables arrive with their phase.

Integrity rules live in the database (constraints), not only in application code, so they also hold for
the future admin panel, scripts and manual SQL. Constraint names are explicit and predictable so that
migrations can alter them later.
"""

from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, MetaData, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
}

KEY_PATTERN = r"^[a-z0-9]+([_-][a-z0-9]+)*$"
# Trims spaces, tabs and newlines: "not blank" must reject whitespace of any kind.
_WHITESPACE = r"E' \t\r\n'"


def _not_blank(column: str) -> CheckConstraint:
    return CheckConstraint(f"btrim({column}, {_WHITESPACE}) <> ''", name=f"{column}_not_blank")


def _key_format(column: str) -> CheckConstraint:
    return CheckConstraint(f"{column} ~ '{KEY_PATTERN}'", name=f"{column}_format")


def _https_or_null(column: str) -> CheckConstraint:
    return CheckConstraint(
        f"{column} IS NULL OR {column} ~ '^https://[^[:space:]]+$'", name=f"{column}_https"
    )


def _sort_order() -> CheckConstraint:
    return CheckConstraint("sort_order >= 0", name="sort_order_non_negative")


def _date_order() -> CheckConstraint:
    return CheckConstraint("end_date IS NULL OR end_date >= start_date", name="date_order")


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Timestamped:
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ContentSlot(Timestamped, Base):
    __tablename__ = "content_slot"
    __table_args__ = (_key_format("key"), _not_blank("value"))

    # Long enough for a per-project override such as seo_project_<slug>_description.
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class Skill(Timestamped, Base):
    __tablename__ = "skill"
    __table_args__ = (
        UniqueConstraint("category", "name"),
        UniqueConstraint("seed_key"),
        _not_blank("name"),
        _not_blank("category"),
        _sort_order(),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Stable identity of a seeded row, so renaming it in the future admin panel never causes a duplicate.
    seed_key: Mapped[str | None] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(100))
    category_de: Mapped[str] = mapped_column(String(100), server_default="")
    sort_order: Mapped[int] = mapped_column(server_default="0")


class Experience(Timestamped, Base):
    __tablename__ = "experience"
    __table_args__ = (
        UniqueConstraint("seed_key"),
        _not_blank("title"),
        _not_blank("org"),
        _date_order(),
        _sort_order(),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    seed_key: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    org: Mapped[str] = mapped_column(String(200))
    start_date: Mapped[date]
    end_date: Mapped[date | None]  # NULL means "present"
    description: Mapped[str] = mapped_column(Text, server_default="")
    # German texts (milestone L5): empty means "not written yet". The English columns are never touched.
    title_de: Mapped[str] = mapped_column(String(200), server_default="")
    description_de: Mapped[str] = mapped_column(Text, server_default="")
    sort_order: Mapped[int] = mapped_column(server_default="0")


class Education(Timestamped, Base):
    __tablename__ = "education"
    __table_args__ = (
        UniqueConstraint("seed_key"),
        _not_blank("title"),
        _not_blank("school"),
        _date_order(),
        _sort_order(),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    seed_key: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    school: Mapped[str] = mapped_column(String(200))
    title_de: Mapped[str] = mapped_column(String(200), server_default="")
    start_date: Mapped[date]
    end_date: Mapped[date | None]
    sort_order: Mapped[int] = mapped_column(server_default="0")


class Certification(Timestamped, Base):
    __tablename__ = "certification"
    __table_args__ = (_not_blank("title"), _not_blank("issuer"), _https_or_null("url"), _sort_order())

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    issuer: Mapped[str] = mapped_column(String(200))
    title_de: Mapped[str] = mapped_column(String(200), server_default="")  # optional German name
    issued_date: Mapped[date | None]
    url: Mapped[str | None] = mapped_column(String(300))
    sort_order: Mapped[int] = mapped_column(server_default="0")


class Project(Timestamped, Base):
    __tablename__ = "project"
    __table_args__ = (
        _key_format("slug"),
        _not_blank("title"),
        _not_blank("summary"),
        _https_or_null("github_url"),
        _https_or_null("docs_url"),
        _https_or_null("external_url"),
        # The optional walkthrough: exactly these YouTube hosts, https, no user name or port (app/web.py
        # repeats the rule for the form and the template). Ordinary link only, never an embedded player.
        CheckConstraint(
            "video_url IS NULL OR video_url ~* "
            "'^https://(youtube\\.com|www\\.youtube\\.com|m\\.youtube\\.com|youtu\\.be)/[^[:space:]\\\\@]+$'",
            name="video_url_youtube",
        ),
        # /projects/<slug> is the case study; the interactive demo lives one level below it.
        CheckConstraint(
            "demo_path IS NULL OR demo_path ~ '^/projects/[a-z0-9-]+/demo$'", name="demo_path_local"
        ),
        _sort_order(),
    )

    slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    stack: Mapped[str] = mapped_column(Text, server_default="")
    # Case-study sections (FR3). Empty is allowed: a card-only project has none.
    problem: Mapped[str] = mapped_column(Text, server_default="")
    architecture: Mapped[str] = mapped_column(Text, server_default="")
    decisions: Mapped[str] = mapped_column(Text, server_default="")
    challenges: Mapped[str] = mapped_column(Text, server_default="")
    trade_offs: Mapped[str] = mapped_column(Text, server_default="")
    testing: Mapped[str] = mapped_column(Text, server_default="")
    lessons: Mapped[str] = mapped_column(Text, server_default="")
    title_de: Mapped[str] = mapped_column(String(200), server_default="")  # optional German title
    summary_de: Mapped[str] = mapped_column(Text, server_default="")
    problem_de: Mapped[str] = mapped_column(Text, server_default="")
    architecture_de: Mapped[str] = mapped_column(Text, server_default="")
    decisions_de: Mapped[str] = mapped_column(Text, server_default="")
    challenges_de: Mapped[str] = mapped_column(Text, server_default="")
    trade_offs_de: Mapped[str] = mapped_column(Text, server_default="")
    testing_de: Mapped[str] = mapped_column(Text, server_default="")
    lessons_de: Mapped[str] = mapped_column(Text, server_default="")
    github_url: Mapped[str | None] = mapped_column(String(300))
    demo_path: Mapped[str | None] = mapped_column(String(100))
    docs_url: Mapped[str | None] = mapped_column(String(300))
    external_url: Mapped[str | None] = mapped_column(String(300))
    video_url: Mapped[str | None] = mapped_column(String(300))  # optional YouTube link (decision 0011)
    image: Mapped[str | None] = mapped_column(String(300))
    sort_order: Mapped[int] = mapped_column(server_default="0")


class Setting(Timestamped, Base):
    __tablename__ = "setting"
    __table_args__ = (_key_format("key"),)

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class AdminUser(Timestamped, Base):
    """The one admin account. The one-time-code secret is derived from totp_salt and a server key."""

    __tablename__ = "admin_user"
    __table_args__ = (CheckConstraint("id = 1", name="single_account"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(String(200))
    totp_salt: Mapped[str] = mapped_column(String(64))
    # The last time step a code was accepted for, so a code cannot be used twice.
    totp_last_step: Mapped[int] = mapped_column(BigInteger, server_default="0")


class AdminRecoveryCode(Base):
    __tablename__ = "admin_recovery_code"

    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)


class AdminSession(Base):
    __tablename__ = "admin_session"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginAttempt(Base):
    __tablename__ = "login_attempt"

    id: Mapped[int] = mapped_column(primary_key=True)
    address: Mapped[str] = mapped_column(String(64), index=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SeedRecord(Base):
    """Remembers what the seed has already offered, so deleted content is not silently recreated."""

    __tablename__ = "seed_record"

    entity: Mapped[str] = mapped_column(String(32), primary_key=True)
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    seeded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
