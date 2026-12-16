"""Events, ticket tiers and promo codes (Milestone 3, D-026, D-027).

Money is integer paise; times are timestamptz in UTC (D-019). Enum-like columns are varchar
with CHECK constraints, like users.role (D-025). Hold/sale counters arrive in Milestone 5.

Revision ID: aadc6bf9085c
Revises: 2de023ff1663
Create Date: 2026-12-16
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "aadc6bf9085c"
down_revision: str | None = "2de023ff1663"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CATEGORIES = (
    "concert",
    "comedy",
    "theatre",
    "workshop",
    "sports",
    "festival",
    "conference",
    "other",
)


def _in(column: str, values: Sequence[str]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _id() -> sa.Column[Any]:
    return sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False)


def _ts(name: str, *, nullable: bool = False, default_now: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if default_now else None,
        nullable=nullable,
    )


def _stamps() -> list[sa.Column[Any]]:
    return [_ts("created_at", default_now=True), _ts("updated_at", default_now=True)]


def upgrade() -> None:
    op.create_table(
        "events",
        _id(),
        sa.Column("organiser_id", sa.UUID(), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("venue_name", sa.String(120), server_default="", nullable=False),
        sa.Column("venue_address", sa.String(300), server_default="", nullable=False),
        sa.Column("city", sa.String(80), server_default="", nullable=False),
        sa.Column("timezone", sa.String(64), server_default="Asia/Kolkata", nullable=False),
        _ts("starts_at"),
        _ts("ends_at"),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("cover_image_key", sa.String(255), nullable=True),
        sa.Column("status", sa.String(20), server_default="draft", nullable=False),
        _ts("published_at", nullable=True),
        _ts("cancelled_at", nullable=True),
        *_stamps(),
        sa.CheckConstraint(_in("category", CATEGORIES), name=op.f("ck_events_event_category")),
        sa.CheckConstraint(
            _in("status", ("draft", "published", "cancelled")), name=op.f("ck_events_event_status")
        ),
        sa.CheckConstraint("ends_at > starts_at", name=op.f("ck_events_ends_after_starts")),
        sa.CheckConstraint("capacity BETWEEN 1 AND 100000", name=op.f("ck_events_capacity_range")),
        sa.ForeignKeyConstraint(
            ["organiser_id"],
            ["users.id"],
            name=op.f("fk_events_organiser_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events")),
        sa.UniqueConstraint("slug", name=op.f("uq_events_slug")),
    )
    op.create_index(op.f("ix_events_organiser_id"), "events", ["organiser_id"])
    op.create_index(op.f("ix_events_status"), "events", ["status"])
    op.create_index(op.f("ix_events_starts_at"), "events", ["starts_at"])

    op.create_table(
        "ticket_tiers",
        _id(),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("description", sa.String(300), server_default="", nullable=False),
        sa.Column("price_paise", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        _ts("sale_starts_at", nullable=True),
        _ts("sale_ends_at", nullable=True),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        *_stamps(),
        sa.CheckConstraint("price_paise >= 100", name=op.f("ck_ticket_tiers_price_min_one_rupee")),
        sa.CheckConstraint("quantity >= 1", name=op.f("ck_ticket_tiers_quantity_positive")),
        sa.CheckConstraint(
            "sale_starts_at IS NULL OR sale_ends_at IS NULL OR sale_starts_at < sale_ends_at",
            name=op.f("ck_ticket_tiers_sale_window_order"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            name=op.f("fk_ticket_tiers_event_id_events"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ticket_tiers")),
    )
    op.create_index(op.f("ix_ticket_tiers_event_id"), "ticket_tiers", ["event_id"])

    op.create_table(
        "promo_codes",
        _id(),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("max_uses", sa.Integer(), nullable=True),
        _ts("valid_from", nullable=True),
        _ts("valid_until", nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            _in("kind", ("percent", "flat")), name=op.f("ck_promo_codes_promo_kind")
        ),
        sa.CheckConstraint("code ~ '^[A-Z0-9-]{3,20}$'", name=op.f("ck_promo_codes_code_format")),
        sa.CheckConstraint(
            "(kind = 'percent' AND value BETWEEN 1 AND 100) OR (kind = 'flat' AND value >= 100)",
            name=op.f("ck_promo_codes_value_range"),
        ),
        sa.CheckConstraint(
            "max_uses IS NULL OR max_uses >= 1", name=op.f("ck_promo_codes_max_uses_positive")
        ),
        sa.CheckConstraint(
            "valid_from IS NULL OR valid_until IS NULL OR valid_from < valid_until",
            name=op.f("ck_promo_codes_valid_window_order"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            name=op.f("fk_promo_codes_event_id_events"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_promo_codes")),
        # Also serves as the index on event_id (its leading column).
        sa.UniqueConstraint("event_id", "code", name=op.f("uq_promo_codes_event_id_code")),
    )


def downgrade() -> None:
    op.drop_table("promo_codes")
    op.drop_table("ticket_tiers")
    op.drop_table("events")
