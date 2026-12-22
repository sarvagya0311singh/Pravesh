""" "Email my tickets again" (Milestone 11): one more notification kind.

Revision ID: d7b3c9e5a1f2
Revises: c4e1a7d2b9f0
Create Date: 2026-12-22

"""

from collections.abc import Sequence

from alembic import op

revision: str = "d7b3c9e5a1f2"
down_revision: str | Sequence[str] | None = "c4e1a7d2b9f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KINDS = (
    "'ticket_confirmation', 'refund_notice', 'verify_email', 'password_reset', 'staff_invite',"
    " 'event_changed', 'event_reminder'"
)
NEW_KINDS = OLD_KINDS + ", 'ticket_resend'"


def _kind_check(kinds: str) -> None:
    op.drop_constraint(op.f("ck_notifications_notification_kind"), "notifications", type_="check")
    op.create_check_constraint(
        op.f("ck_notifications_notification_kind"), "notifications", f"kind IN ({kinds})"
    )


def upgrade() -> None:
    _kind_check(NEW_KINDS)


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE kind = 'ticket_resend'")
    _kind_check(OLD_KINDS)
