"""Longer content slot keys; demo paths move to /projects/<slug>/demo.

Backward compatible: the previous image reads and writes the widened columns unchanged. The demo_path rule
is stricter, which is safe only because nothing has ever set that column. Downgrading fails, instead of
losing data, if a key longer than 64 characters or any demo_path exists.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _resize(length: int, old: int) -> None:
    for table in ("content_slot", "seed_record"):
        op.alter_column(table, "key", type_=sa.String(length), existing_type=sa.String(old))


def _demo_path(pattern: str) -> None:
    name = op.f("ck_project_demo_path_local")
    op.drop_constraint(name, "project", type_="check")
    op.create_check_constraint(name, "project", f"demo_path IS NULL OR demo_path ~ '{pattern}'")


def upgrade() -> None:
    _resize(128, 64)
    _demo_path("^/projects/[a-z0-9-]+/demo$")


def downgrade() -> None:
    _demo_path("^/projects/[a-z0-9-]+$")
    _resize(64, 128)
