"""Event change and reminder emails (Milestone 11): two new notification kinds.

Revision ID: c4e1a7d2b9f0
Revises: b13ae5753804
Create Date: 2026-12-22

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c4e1a7d2b9f0"
down_revision: str | Sequence[str] | None = "b13ae5753804"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KINDS = (
    "'ticket_confirmation', 'refund_notice', 'verify_email', 'password_reset', 'staff_invite'"
)
NEW_KINDS = OLD_KINDS + ", 'event_changed', 'event_reminder'"


def _kind_check(kinds: str) -> None:
    op.drop_constraint(op.f("ck_notifications_notification_kind"), "notifications", type_="check")
    op.create_check_constraint(
        op.f("ck_notifications_notification_kind"), "notifications", f"kind IN ({kinds})"
    )


def upgrade() -> None:
    _kind_check(NEW_KINDS)


def downgrade() -> None:
    # The old CHECK can't hold these rows.
    op.execute("DELETE FROM notifications WHERE kind IN ('event_changed', 'event_reminder')")
    _kind_check(OLD_KINDS)
