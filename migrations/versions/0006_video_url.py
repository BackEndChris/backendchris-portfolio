"""Optional YouTube walkthrough link per project.

Backward compatible and non-destructive: one new nullable column (all rows start empty) and a check
constraint on it, which no existing row can violate. No existing column, row or constraint changes; the
previous image ignores the column. Downgrade is only for development: it drops the column.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

HOSTS = r"(youtube\.com|www\.youtube\.com|m\.youtube\.com|youtu\.be)"


def upgrade() -> None:
    op.add_column("project", sa.Column("video_url", sa.String(length=300), nullable=True))
    op.create_check_constraint(
        op.f("ck_project_video_url_youtube"),
        "project",
        f"video_url IS NULL OR video_url ~* '^https://{HOSTS}/[^[:space:]\\\\@]+$'",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_project_video_url_youtube"), "project", type_="check")
    op.drop_column("project", "video_url")
