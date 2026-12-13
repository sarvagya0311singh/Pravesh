# Pravesh: progress

Last updated: 2026-12-13

## Current phase

**Planning** (no code yet).

## Done

- Requirements and scope agreed (`docs/PROJECT.md`).
- Stack and high-level architecture chosen: React + FastAPI modular monolith (D-002, D-003).
- Cost plan: free or nearly free (D-007).
- Design skills set up for both accounts (D-010).
- Shared-memory files created (D-009).
- Brain/builder workflow agreed (D-011). Once the GitHub repo exists, attach it to the brain chat.

## Next steps (in order)

1. Discuss the architecture in more detail (module boundaries, checkout/hold design, auth approach).
2. Review gaps and risks in the plan.
3. Windows setup guide: WSL2, Node, Python, Docker Desktop, Git, VS Code, Claude Code.
4. Database schema (tables and relationships).
5. Folder structure and API outline.
6. Rewrite the milestone plan for the B1 stack.
7. Milestone 1: project setup.

## Milestones (draft, to be rewritten for B1)

1. Setup (WSL2, Docker Compose, FastAPI + React skeletons, linting, Git repo)
2. Auth + roles
3. Events + ticket tiers (organiser side)
4. Public event pages
5. Checkout + inventory holds
6. Razorpay payment + webhook + order confirmation
7. QR tickets + email
8. Check-in scanner PWA
9. Organiser dashboard + refunds + CSV export
10. Tests, k6 load test, CI, deployment, README

## Open questions

- How many hours per week can the user give the project? (Needed to date the milestones.)
- What should the two Claude accounts be called in the changelog? (Currently "Account A" and "Account B".)

## Blockers

None.
