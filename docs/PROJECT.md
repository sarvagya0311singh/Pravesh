# Pravesh: project overview

*Pravesh* means "entry". It is an event-ticketing platform: organisers create events and sell tickets online, buyers pay and get a QR ticket by email, and staff scan the QR codes at the venue to check people in.

## Goals

- Learn end-to-end full-stack development with a real Python backend: auth, payments, background jobs, real-time-ish check-in and reliability.
- A portfolio project whose headline result is **no overselling under load**, proven with a k6 load test (for example 500 concurrent buyers for 100 seats gives exactly 100 sold).
- The user wants to understand what gets built, not just have it built.

## Roles

- **Buyer**: browses events, buys tickets, sees "My tickets".
- **Organiser**: creates and manages events, ticket tiers, promo codes, sales and refunds.
- **Check-in staff**: scans tickets at the door (invited by an organiser).
- **Admin**: basic platform oversight (minimal).

## MVP features

1. Auth: email/password + Google sign-in, with roles.
2. Events: create, edit, publish; title, description, venue, time-zone-aware date and time, cover image, capacity.
3. Ticket tiers (Early Bird, General, VIP) with their own price, quantity and sale window. Promo codes (percentage or flat, usage limits).
4. Checkout with inventory holds of about 10 minutes; expired holds release the tickets.
5. Razorpay payment (test mode). Orders are confirmed only by a verified, idempotent webhook.
6. Tickets with a unique signed QR code, emailed to the buyer and visible in the app.
7. Check-in scanner PWA: camera scan, signature check, mark as used, block duplicate entry.
8. Organiser dashboard: sales per tier, revenue, live check-in count, attendee CSV export, refunds.
9. No overselling under load, proven with k6 and documented in the README.

## Not now (stretch goals)

Seat maps, waitlist, Apple/Google Wallet passes, resale, AI-written descriptions, offline scanning, splitting the backend into microservices, micro frontends.

## Constraints

- The user is in India: Razorpay (UPI, cards), **test mode only**.
- Personal project with no revenue: stay on free tiers, keep costs at or near zero.
- Development on Windows with WSL2 (Ubuntu), Docker Desktop, VS Code, Git/GitHub and Claude Code.
- Two Claude accounts work on the project (see `CLAUDE.md`).
