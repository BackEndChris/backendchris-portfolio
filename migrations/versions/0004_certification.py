"""Certifications.

Backward compatible: only adds a table, which the previous image ignores.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "certification",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("issuer", sa.String(200), nullable=False),
        sa.Column("issued_date", sa.Date(), nullable=True),
        sa.Column("url", sa.String(300), nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(r"btrim(title, E' \t\r\n') <> ''", name=op.f("ck_certification_title_not_blank")),
        sa.CheckConstraint(
            r"btrim(issuer, E' \t\r\n') <> ''", name=op.f("ck_certification_issuer_not_blank")
        ),
        sa.CheckConstraint(
            "url IS NULL OR url ~ '^https://[^[:space:]]+$'", name=op.f("ck_certification_url_https")
        ),
        sa.CheckConstraint("sort_order >= 0", name=op.f("ck_certification_sort_order_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_certification")),
    )


def downgrade() -> None:
    op.drop_table("certification")
