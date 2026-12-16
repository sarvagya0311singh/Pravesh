"""Tickets module (Milestone 7, D-048, D-049): one ticket per paid seat, signed QR tokens.

Public functions for other modules (they run in the caller's transaction):

    from app.modules import tickets
    await tickets.issue_for_order(db, tickets.PaidOrder(...))   # when an order is paid
    await tickets.void_order_tickets(db, order_id, reason=...)  # when it is refunded

Event cancellation voids tickets through the events cancel hook (registered on import).
"""

from app.modules.tickets.models import VoidReason
from app.modules.tickets.service import (
    PaidItem,
    PaidOrder,
    issue_for_order,
    void_order_tickets,
)

__all__ = ["PaidItem", "PaidOrder", "VoidReason", "issue_for_order", "void_order_tickets"]
