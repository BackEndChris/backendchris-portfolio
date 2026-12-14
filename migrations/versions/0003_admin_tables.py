"""Admin account, recovery codes, sessions and login attempts.

Backward compatible: only adds tables, which the previous image ignores.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _timestamp(name: str, **kwargs) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, **kwargs)


def upgrade() -> None:
    op.create_table(
        "admin_user",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.String(200), nullable=False),
        sa.Column("totp_salt", sa.String(64), nullable=False),
        sa.Column("totp_last_step", sa.BigInteger(), server_default="0", nullable=False),
        _timestamp("updated_at", server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name=op.f("ck_admin_user_single_account")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_user")),
    )
    op.create_table(
        "admin_recovery_code",
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.PrimaryKeyConstraint("code_hash", name=op.f("pk_admin_recovery_code")),
    )
    op.create_table(
        "admin_session",
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("csrf_token", sa.String(64), nullable=False),
        _timestamp("last_seen_at"),
        _timestamp("expires_at"),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_admin_session")),
    )
    op.create_table(
        "login_attempt",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("address", sa.String(64), nullable=False),
        _timestamp("attempted_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_login_attempt")),
    )
    op.create_index(op.f("ix_login_attempt_address"), "login_attempt", ["address"])


def downgrade() -> None:
    for table in ("login_attempt", "admin_session", "admin_recovery_code", "admin_user"):
        op.drop_table(table)
