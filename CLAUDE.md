# Pravesh: instructions for Claude

Pravesh is an event-ticketing platform (like BookMyShow) built as a learning and portfolio project.
**Two different Claude accounts work on this project.** Neither remembers what the other did.
The files in this repo are the only shared memory, so reading and updating them is mandatory.

## At the start of every session (in this order)

1. `git pull`, then check which branch you are on.
2. Read `docs/PROGRESS.md`: where the project is, what is in progress, what comes next.
3. Read the latest entries in `CHANGELOG.md`: what the last session (possibly the other account) did.
4. Read `docs/DECISIONS.md` before proposing anything that touches the stack, architecture or conventions.
5. Read `docs/ARCHITECTURE.md` when changing structure, and `DESIGN.md` before any UI work.
6. Tell the user in 2-3 lines what you understood (current state and next step) before starting work.

## At the end of every session (before the last commit)

1. Add an entry at the top of `CHANGELOG.md` (date, account, branch, what changed, files touched).
2. Update `docs/PROGRESS.md` (status, next step, blockers, open questions).
3. If a decision was made, add it to `docs/DECISIONS.md` with the next number. Update `docs/ARCHITECTURE.md` if the architecture changed.
4. Commit the doc updates together with the code they describe, then push.

## Rules

- Never silently contradict an **Accepted** decision. To change one, add a new decision that supersedes it and say why.
- Only one account works on a given branch at a time. Always pull before starting and push before stopping.
- Work on `main`. One commit per feature with a clear message. The user and the planning chat review each pushed commit.
- Write tests first for the risky parts: overselling, hold expiry, webhook signature and idempotency, duplicate check-in.
- Secrets only in `.env` (never committed). Razorpay in test mode only.
- No destructive commands (deleting files or data, force-push, dropping tables) without asking the user.
- Explain key decisions in simple words, and after each feature give a short summary of how it works.

## File map

| File | Purpose | Update when |
|---|---|---|
| `CLAUDE.md` | This file: entry point and rules | Rules change |
| `docs/PROJECT.md` | What Pravesh is, scope, MVP vs not-now | Scope changes |
| `docs/ARCHITECTURE.md` | Current stack and architecture (the "now" view) | Architecture changes |
| `docs/DECISIONS.md` | Numbered log of decisions and why (the "history" view) | Any decision is made |
| `docs/PROGRESS.md` | Current status, next steps, blockers, open questions | Every session |
| `docs/DEPLOY.md` | Step-by-step production deployment guide | Deployment setup changes |
| `CHANGELOG.md` | What each session changed, newest first | Every session |
| `DESIGN.md` | Visual design system: tokens, components, motion, content rules (read before any UI work) | Any design decision |
