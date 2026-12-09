"""content tables

Revision ID: 0001
Revises:

Keep migrations backward compatible: the previous app image must still run on the new schema.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "content_slot",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("btrim(value, E' \\t\\r\\n') <> ''", name=op.f("ck_content_slot_value_not_blank")),
        sa.CheckConstraint("key ~ '^[a-z0-9]+([_-][a-z0-9]+)*$'", name=op.f("ck_content_slot_key_format")),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_content_slot")),
    )
    op.create_table(
        "education",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("seed_key", sa.String(length=64), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("school", sa.String(length=200), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("btrim(school, E' \\t\\r\\n') <> ''", name=op.f("ck_education_school_not_blank")),
        sa.CheckConstraint("btrim(title, E' \\t\\r\\n') <> ''", name=op.f("ck_education_title_not_blank")),
        sa.CheckConstraint(
            "end_date IS NULL OR end_date >= start_date", name=op.f("ck_education_date_order")
        ),
        sa.CheckConstraint("sort_order >= 0", name=op.f("ck_education_sort_order_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_education")),
        sa.UniqueConstraint("seed_key", name=op.f("uq_education_seed_key")),
    )
    op.create_table(
        "experience",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("seed_key", sa.String(length=64), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("org", sa.String(length=200), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("btrim(org, E' \\t\\r\\n') <> ''", name=op.f("ck_experience_org_not_blank")),
        sa.CheckConstraint("btrim(title, E' \\t\\r\\n') <> ''", name=op.f("ck_experience_title_not_blank")),
        sa.CheckConstraint(
            "end_date IS NULL OR end_date >= start_date", name=op.f("ck_experience_date_order")
        ),
        sa.CheckConstraint("sort_order >= 0", name=op.f("ck_experience_sort_order_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_experience")),
        sa.UniqueConstraint("seed_key", name=op.f("uq_experience_seed_key")),
    )
    op.create_table(
        "project",
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("stack", sa.Text(), server_default="", nullable=False),
        sa.Column("problem", sa.Text(), server_default="", nullable=False),
        sa.Column("architecture", sa.Text(), server_default="", nullable=False),
        sa.Column("decisions", sa.Text(), server_default="", nullable=False),
        sa.Column("challenges", sa.Text(), server_default="", nullable=False),
        sa.Column("trade_offs", sa.Text(), server_default="", nullable=False),
        sa.Column("testing", sa.Text(), server_default="", nullable=False),
        sa.Column("lessons", sa.Text(), server_default="", nullable=False),
        sa.Column("github_url", sa.String(length=300), nullable=True),
        sa.Column("demo_path", sa.String(length=100), nullable=True),
        sa.Column("docs_url", sa.String(length=300), nullable=True),
        sa.Column("external_url", sa.String(length=300), nullable=True),
        sa.Column("image", sa.String(length=300), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("btrim(summary, E' \\t\\r\\n') <> ''", name=op.f("ck_project_summary_not_blank")),
        sa.CheckConstraint("btrim(title, E' \\t\\r\\n') <> ''", name=op.f("ck_project_title_not_blank")),
        sa.CheckConstraint(
            "demo_path IS NULL OR demo_path ~ '^/projects/[a-z0-9-]+$'",
            name=op.f("ck_project_demo_path_local"),
        ),
        sa.CheckConstraint(
            "docs_url IS NULL OR docs_url ~ '^https://[^[:space:]]+$'", name=op.f("ck_project_docs_url_https")
        ),
        sa.CheckConstraint(
            "external_url IS NULL OR external_url ~ '^https://[^[:space:]]+$'",
            name=op.f("ck_project_external_url_https"),
        ),
        sa.CheckConstraint(
            "github_url IS NULL OR github_url ~ '^https://[^[:space:]]+$'",
            name=op.f("ck_project_github_url_https"),
        ),
        sa.CheckConstraint("slug ~ '^[a-z0-9]+([_-][a-z0-9]+)*$'", name=op.f("ck_project_slug_format")),
        sa.CheckConstraint("sort_order >= 0", name=op.f("ck_project_sort_order_non_negative")),
        sa.PrimaryKeyConstraint("slug", name=op.f("pk_project")),
    )
    op.create_table(
        "seed_record",
        sa.Column("entity", sa.String(length=32), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("seeded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("entity", "key", name=op.f("pk_seed_record")),
    )
    op.create_table(
        "setting",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("key ~ '^[a-z0-9]+([_-][a-z0-9]+)*$'", name=op.f("ck_setting_key_format")),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_setting")),
    )
    op.create_table(
        "skill",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("seed_key", sa.String(length=64), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("btrim(category, E' \\t\\r\\n') <> ''", name=op.f("ck_skill_category_not_blank")),
        sa.CheckConstraint("btrim(name, E' \\t\\r\\n') <> ''", name=op.f("ck_skill_name_not_blank")),
        sa.CheckConstraint("sort_order >= 0", name=op.f("ck_skill_sort_order_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_skill")),
        sa.UniqueConstraint("category", "name", name=op.f("uq_skill_category_name")),
        sa.UniqueConstraint("seed_key", name=op.f("uq_skill_seed_key")),
    )


def downgrade() -> None:
    op.drop_table("skill")
    op.drop_table("setting")
    op.drop_table("seed_record")
    op.drop_table("project")
    op.drop_table("experience")
    op.drop_table("education")
    op.drop_table("content_slot")
