"""Booking orders and inventory counters (Milestone 5, D-035 to D-037).

Adds the counters (existing rows are backfilled with 0 by the server defaults) and their
CHECKs, which make the database itself refuse to oversell: reserved_count <= quantity.
Adds orders (a pending_payment order is the seat hold) and order items with price and name
snapshots. The partial unique index allows one active hold per buyer per event (D-016).

Revision ID: 724c7bd98e29
Revises: 3d404b91d070
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "724c7bd98e29"
down_revision: str | Sequence[str] | None = "3d404b91d070"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PENDING = sa.text("status = 'pending_payment'")


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending_payment', 'paid', 'expired', 'cancelled', 'refunded')",
            name=op.f("ck_orders_order_status"),
        ),
        sa.Column("hold_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("subtotal_paise", sa.Integer(), nullable=False),
        sa.Column("discount_paise", sa.Integer(), nullable=False),
        sa.Column("total_paise", sa.Integer(), nullable=False),
        sa.Column("promo_code_id", sa.UUID(), nullable=True),
        sa.Column("promo_code", sa.String(length=20), nullable=True),
        sa.Column("currency", sa.String(length=3), server_default="INR", nullable=False),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("razorpay_order_id", sa.String(length=64), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("discount_paise >= 0", name=op.f("ck_orders_discount_non_negative")),
        sa.CheckConstraint("subtotal_paise >= 0", name=op.f("ck_orders_subtotal_non_negative")),
        sa.CheckConstraint(
            "total_paise = subtotal_paise - discount_paise", name=op.f("ck_orders_total_adds_up")
        ),
        sa.ForeignKeyConstraint(
            ["event_id"], ["events.id"], name=op.f("fk_orders_event_id_events"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["promo_code_id"],
            ["promo_codes.id"],
            name=op.f("fk_orders_promo_code_id_promo_codes"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_orders_user_id_users"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name=op.f("uq_orders_user_id_idempotency_key")
        ),
    )
    op.create_index(op.f("ix_orders_event_id"), "orders", ["event_id"], unique=False)
    op.create_index(
        "ix_orders_pending_expiry",
        "orders",
        ["hold_expires_at"],
        unique=False,
        postgresql_where=PENDING,
    )
    op.create_index(op.f("ix_orders_user_id"), "orders", ["user_id"], unique=False)
    op.create_index(
        "uq_orders_one_active_hold",
        "orders",
        ["user_id", "event_id"],
        unique=True,
        postgresql_where=PENDING,
    )
    op.create_table(
        "order_items",
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("order_id", sa.UUID(), nullable=False),
        sa.Column("tier_id", sa.UUID(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_paise", sa.Integer(), nullable=False),
        sa.Column("tier_name", sa.String(length=60), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("quantity BETWEEN 1 AND 4", name=op.f("ck_order_items_quantity_range")),
        sa.CheckConstraint("unit_price_paise >= 100", name=op.f("ck_order_items_unit_price_min")),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            name=op.f("fk_order_items_order_id_orders"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tier_id"],
            ["ticket_tiers.id"],
            name=op.f("fk_order_items_tier_id_ticket_tiers"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
    )
    op.create_index(op.f("ix_order_items_order_id"), "order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_order_items_tier_id"), "order_items", ["tier_id"], unique=False)
    op.add_column(
        "promo_codes", sa.Column("used_count", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(
        "ticket_tiers",
        sa.Column("reserved_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "ticket_tiers", sa.Column("sold_count", sa.Integer(), server_default="0", nullable=False)
    )
    for name, condition in (
        ("reserved_non_negative", "reserved_count >= 0"),
        ("reserved_within_quantity", "reserved_count <= quantity"),
        ("sold_non_negative", "sold_count >= 0"),
        ("sold_within_reserved", "sold_count <= reserved_count"),
    ):
        op.create_check_constraint(op.f(f"ck_ticket_tiers_{name}"), "ticket_tiers", condition)
    op.create_check_constraint(
        op.f("ck_promo_codes_used_non_negative"), "promo_codes", "used_count >= 0"
    )
    op.create_check_constraint(
        op.f("ck_promo_codes_used_within_max"),
        "promo_codes",
        "max_uses IS NULL OR used_count <= max_uses",
    )


def downgrade() -> None:
    # Dropping the columns drops their CHECK constraints too.
    op.drop_column("ticket_tiers", "sold_count")
    op.drop_column("ticket_tiers", "reserved_count")
    op.drop_column("promo_codes", "used_count")
    op.drop_index(op.f("ix_order_items_tier_id"), table_name="order_items")
    op.drop_index(op.f("ix_order_items_order_id"), table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("uq_orders_one_active_hold", table_name="orders", postgresql_where=PENDING)
    op.drop_index(op.f("ix_orders_user_id"), table_name="orders")
    op.drop_index("ix_orders_pending_expiry", table_name="orders", postgresql_where=PENDING)
    op.drop_index(op.f("ix_orders_event_id"), table_name="orders")
    op.drop_table("orders")
