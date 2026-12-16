"""Booking: holds and orders (Milestone 5); payments, webhooks and refunds come later.

A pending_payment order *is* the seat hold (D-036). Seats and promo uses are taken through
the events module's public inventory functions (app.modules.events.inventory), never by
querying its tables, and every change happens in one Postgres transaction (D-014, D-035).
"""
