"""Payments (Milestone 6): Razorpay orders, the webhook, server-side verification,
reconciliation, late payments and refunds (D-041 to D-045). Uses booking only through
`app.modules.booking.settlement` and events only through `app.modules.events.inventory`."""

# Registers the event-cancellation hooks (D-062) whenever payments is loaded.
from app.modules.payments import refunds as refunds
from app.modules.payments.service import order_ref as order_ref
