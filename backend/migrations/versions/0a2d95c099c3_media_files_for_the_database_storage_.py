"""Covers in the database (Milestone 14): the media_files table for STORAGE_BACKEND=database.

Render's free disk is wiped whenever the service sleeps, so uploaded covers are kept in
Postgres there (D-085). Development and the own server keep files on disk and leave this
table empty.

Revision ID: 0a2d95c099c3
Revises: d7b3c9e5a1f2
Create Date: 2026-12-28

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0a2d95c099c3"
down_revision: str | Sequence[str] | None = "d7b3c9e5a1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media_files",
        sa.Column("key", sa.String(length=200), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_media_files")),
    )


def downgrade() -> None:
    op.drop_table("media_files")
