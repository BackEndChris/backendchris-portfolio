"""German texts, next to the English ones.

Backward compatible and non-destructive: only adds columns that default to the empty text. No existing
column, row or constraint changes and nothing is copied, so every English text, identifier and edit is
exactly as it was; the previous image ignores the new columns. Single texts (headline, biography, ...)
need no change: their German version is stored in the content_slot table under "<key>_de".

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

COLUMNS = {
    "project": [
        ("title_de", 200),
        ("summary_de", None),
        ("problem_de", None),
        ("architecture_de", None),
        ("decisions_de", None),
        ("challenges_de", None),
        ("trade_offs_de", None),
        ("testing_de", None),
        ("lessons_de", None),
    ],
    "experience": [("title_de", 200), ("description_de", None)],
    "education": [("title_de", 200)],
    "certification": [("title_de", 200)],
    "skill": [("category_de", 100)],
}


def upgrade() -> None:
    for table, columns in COLUMNS.items():
        for name, length in columns:
            kind = sa.String(length) if length else sa.Text()
            op.add_column(table, sa.Column(name, kind, server_default="", nullable=False))


def downgrade() -> None:
    for table, columns in COLUMNS.items():
        for name, _ in columns:
            op.drop_column(table, name)
