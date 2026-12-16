"""Public listing index (D-031).

The public catalogue lists published events in start order, so one (status, starts_at)
index serves it. It replaces the single-column status index, which it makes redundant.
A city index isn't added: city is filtered within the (small) set of upcoming events.

Revision ID: 3d404b91d070
Revises: aadc6bf9085c
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op

revision: str = "3d404b91d070"
down_revision: str | Sequence[str] | None = "aadc6bf9085c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_events_status_starts_at", "events", ["status", "starts_at"])
    op.drop_index("ix_events_status", table_name="events")


def downgrade() -> None:
    op.create_index("ix_events_status", "events", ["status"])
    op.drop_index("ix_events_status_starts_at", table_name="events")
