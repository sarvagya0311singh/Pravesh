"""The load test's helper commands (D-068). Development only; `make loadtest` runs them.

    uv run python -m app.loadtest prepare            create, migrate and empty the database
    uv run python -m app.loadtest setup --out DIR    one event (100 seats), 500 logged-in buyers
    uv run python -m app.loadtest confirm --out DIR --base-url URL   pay every hold (webhooks)
    uv run python -m app.loadtest check --out DIR --gate on|off --results FILE
    uv run python -m app.loadtest summary FILE...    the results table

It only ever touches a database whose name ends in `_loadtest` and Redis database 14
(`loadtest/run.sh` sets both), because `prepare` empties every table (app/devdb.py).
Buyers get sessions written straight into the database, so the login rate limit never gets
in the way, and the confirm step goes through the real webhook endpoint with correctly
signed bodies, exactly as Razorpay would call it.
"""

import argparse
import asyncio
import hashlib
import hmac
import json
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import func, select, text, update
from sqlalchemy.engine import make_url

import app.main  # noqa: F401  (registers every model)
from app import devdb
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.core.redis import redis_client
from app.modules.booking import gate
from app.modules.booking.models import Order, OrderStatus
from app.modules.events.models import Category, Event, EventStatus, TicketTier
from app.modules.identity.models import Role, Session, User
from app.modules.identity.security import hash_token, new_session_token
from app.modules.tickets.models import Ticket, TicketStatus

BACKEND_DIR = Path(__file__).resolve().parents[1]
PRICE_PAISE = 49900


def _guard() -> None:
    database = make_url(get_settings().database_url).database or ""
    if why := devdb.refusal():
        sys.exit(f"Refusing: {why}")
    if not database.endswith("_loadtest"):
        sys.exit(f"Refusing: the load test runs on a *_loadtest database, not {database!r}.")


async def _orders_inserted() -> int:
    """Rows ever inserted into orders, including rolled-back ones: every checkout that ran the
    reservation transaction inserts its order row first (D-068's "reached Postgres").
    Postgres publishes these counters lazily (an idle connection flushes its numbers within
    about 10 seconds), so wait until the number has stopped moving for 12 seconds."""
    last, stable_since = -1, time.monotonic()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        async with engine.connect() as conn:
            value = await conn.scalar(
                text("SELECT n_tup_ins FROM pg_stat_user_tables WHERE relname = 'orders'")
            )
        value = int(value or 0)
        if value != last:
            last, stable_since = value, time.monotonic()
        elif time.monotonic() - stable_since >= 12:
            return value
        await asyncio.sleep(0.5)
    return last


# --- prepare ------------------------------------------------------------------------------


async def prepare() -> None:
    await devdb.reset()
    print("Load-test database ready and empty.")


# --- setup --------------------------------------------------------------------------------


async def setup(out: Path, users: int, seats: int) -> None:
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    async with SessionLocal() as db:
        organiser = User(email="lt-organiser@example.com", name="Load Test", role=Role.ORGANISER)
        db.add(organiser)
        await db.flush()
        start = now + timedelta(days=30)
        event = Event(
            organiser_id=organiser.id,
            slug=f"load-test-{uuid.uuid4().hex[:6]}",
            title="Load Test Night",
            category=Category.COMEDY,
            venue_name="Test Hall",
            city="Mumbai",
            starts_at=start,
            ends_at=start + timedelta(hours=2),
            capacity=seats,
            status=EventStatus.PUBLISHED,
            published_at=now,
            tiers=[TicketTier(name="General", price_paise=PRICE_PAISE, quantity=seats)],
        )
        db.add(event)
        buyers = [User(email=f"lt-buyer-{i}@example.com", name=f"Buyer {i}") for i in range(users)]
        db.add_all(buyers)
        await db.flush()
        tokens = []
        for buyer in buyers:
            token = new_session_token()
            tokens.append(token)
            db.add(
                Session(
                    user_id=buyer.id,
                    token_hash=hash_token(token),
                    expires_at=now + timedelta(days=1),
                    last_seen_at=now,
                )
            )
        await db.commit()
        await db.refresh(event, ["tiers"])
        tier_id = event.tiers[0].id

    async with SessionLocal() as db:
        counters = await gate.resync(db, now=now)
    baseline = await _orders_inserted()
    scenario = {
        "event_id": str(event.id),
        "event_slug": event.slug,
        "tier_id": str(tier_id),
        "seats": seats,
        "users": users,
        "origin": get_settings().cors_origin_list[0],
        "orders_inserted_before": baseline,
        "gate_counters": counters,
    }
    (out / "scenario.json").write_text(json.dumps(scenario, indent=2))
    (out / "users.json").write_text(json.dumps(tokens))
    print(f"Set up {users} buyers for {seats} seats (gate counters written: {counters}).")


# --- confirm ------------------------------------------------------------------------------


def _signed_webhook(order: Order, rzp_order_id: str) -> tuple[bytes, dict[str, str]]:
    entity = {
        "id": f"pay_LT{uuid.uuid4().hex[:14]}",
        "entity": "payment",
        "order_id": rzp_order_id,
        "amount": order.total_paise,
        "currency": "INR",
        "status": "captured",
        "method": "upi",
    }
    body = json.dumps(
        {"event": "payment.captured", "payload": {"payment": {"entity": entity}}}
    ).encode()
    secret = get_settings().razorpay_webhook_secret.encode()
    return body, {
        "Content-Type": "application/json",
        "X-Razorpay-Signature": hmac.new(secret, body, hashlib.sha256).hexdigest(),
        "x-razorpay-event-id": f"evt_LT{uuid.uuid4().hex[:14]}",
    }


async def confirm(out: Path, base_url: str) -> None:
    scenario = json.loads((out / "scenario.json").read_text())
    event_id = uuid.UUID(scenario["event_id"])
    async with SessionLocal() as db:
        holds = list(
            await db.scalars(
                select(Order).where(
                    Order.event_id == event_id, Order.status == OrderStatus.PENDING_PAYMENT
                )
            )
        )
        # What "Pay" does before Checkout (D-043), minus the call to Razorpay.
        ids = {o.id: f"order_LT{o.id.hex}" for o in holds}
        for order in holds:
            await db.execute(
                update(Order).where(Order.id == order.id).values(razorpay_order_id=ids[order.id])
            )
        await db.commit()

    limit = asyncio.Semaphore(20)
    statuses: list[int] = []
    async with httpx.AsyncClient(base_url=base_url, timeout=30) as client:

        async def send(order: Order) -> None:
            body, headers = _signed_webhook(order, ids[order.id])
            async with limit:
                resp = await client.post("/api/payments/webhook", content=body, headers=headers)
            statuses.append(resp.status_code)

        await asyncio.gather(*(send(o) for o in holds))
    bad = [s for s in statuses if s != 200]
    print(f"Sent {len(statuses)} signed payment.captured webhooks ({len(bad)} not 200).")
    if bad:
        sys.exit(1)


# --- check --------------------------------------------------------------------------------


def _k6_metrics(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text())
    metrics = data["metrics"]
    duration = metrics["http_req_duration"]["values"]

    def count(name: str) -> int:
        return int(metrics.get(name, {}).get("values", {}).get("count", 0))

    # Throughput of the burst: requests divided by the time until the last answer (k6's own
    # rate also counts its start-up and shutdown, which says little for a single burst).
    requests = count("http_reqs")
    return {
        "requests": requests,
        "requests_per_second": round(requests / (duration["max"] / 1000), 1),
        "p50_ms": round(duration["med"], 1),
        "p95_ms": round(duration["p(95)"], 1),
        "p99_ms": round(duration["p(99)"], 1),
        "max_ms": round(duration["max"], 1),
        "holds_created": count("holds_created"),
        "sold_out": count("holds_sold_out"),
        "other_4xx": count("holds_other_4xx"),
        "errors_5xx": count("holds_5xx"),
        "failed_connections": count("holds_no_response"),
    }


async def check(out: Path, gate_on: bool, results: Path, orders_inserted_after: int) -> bool:
    scenario = json.loads((out / "scenario.json").read_text())
    seats = scenario["seats"]
    tier_id = uuid.UUID(scenario["tier_id"])
    event_id = uuid.UUID(scenario["event_id"])
    k6 = _k6_metrics(out / f"k6-gate-{'on' if gate_on else 'off'}.json")
    async with SessionLocal() as db:
        reserved, sold = (
            await db.execute(
                select(TicketTier.reserved_count, TicketTier.sold_count).where(
                    TicketTier.id == tier_id
                )
            )
        ).one()
        by_status = dict(
            (
                await db.execute(
                    select(Order.status, func.count())
                    .where(Order.event_id == event_id)
                    .group_by(Order.status)
                )
            ).all()
        )
        valid_tickets = await db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.event_id == event_id, Ticket.status == TicketStatus.VALID)
        )
    reached = orders_inserted_after - scenario["orders_inserted_before"]
    checks = {
        f"exactly {seats} holds succeeded": k6["holds_created"] == seats,
        f"exactly {scenario['users'] - seats} got sold out": k6["sold_out"]
        == scenario["users"] - seats,
        "no 5xx and no failed connections": k6["errors_5xx"] == 0 and k6["failed_connections"] == 0,
        f"reserved_count = sold_count = {seats}": reserved == sold == seats,
        f"exactly {seats} paid orders": by_status.get(OrderStatus.PAID, 0) == seats
        and len(by_status) == 1,
        f"exactly {seats} valid tickets": valid_tickets == seats,
    }
    passed = all(checks.values())
    result = {
        "gate": "on" if gate_on else "off",
        "passed": passed,
        "checks": checks,
        **k6,
        "reached_postgres": reached,
        "reserved_count": reserved,
        "sold_count": sold,
        "paid_orders": by_status.get(OrderStatus.PAID, 0),
        "valid_tickets": valid_tickets,
        "ran_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    results.parent.mkdir(parents=True, exist_ok=True)
    results.write_text(json.dumps(result, indent=2) + "\n")
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    return passed


# --- summary ------------------------------------------------------------------------------


def summary(files: list[Path]) -> None:
    rows = [json.loads(f.read_text()) for f in files]
    header = (
        "| Gate | Result | p50 | p95 | p99 | Requests/s | Holds / sold out | 5xx "
        "| Reached Postgres |"
    )
    print(header)
    print("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(
            f"| {r['gate']} | {'pass' if r['passed'] else 'FAIL'} | {r['p50_ms']:.0f} ms "
            f"| {r['p95_ms']:.0f} ms | {r['p99_ms']:.0f} ms | {r['requests_per_second']:.0f} "
            f"| {r['holds_created']} / {r['sold_out']} | {r['errors_5xx']} "
            f"| {r['reached_postgres']} of {r['requests']} |"
        )


async def _run(args: argparse.Namespace) -> int:
    try:
        if args.command == "prepare":
            await prepare()
        elif args.command == "setup":
            await setup(args.out, args.users, args.seats)
        elif args.command == "confirm":
            await confirm(args.out, args.base_url)
        elif args.command == "reached":
            print(await _orders_inserted())
        elif args.command == "check":
            ok = await check(args.out, args.gate == "on", args.results, args.orders_inserted)
            return 0 if ok else 1
        return 0
    finally:
        await redis_client.aclose()
        await gate.close()
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.loadtest")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare")
    s = sub.add_parser("setup")
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--users", type=int, default=500)
    s.add_argument("--seats", type=int, default=100)
    c = sub.add_parser("confirm")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--base-url", required=True)
    sub.add_parser("reached")
    k = sub.add_parser("check")
    k.add_argument("--out", type=Path, required=True)
    k.add_argument("--gate", choices=["on", "off"], required=True)
    k.add_argument("--results", type=Path, required=True)
    k.add_argument("--orders-inserted", type=int, required=True)
    m = sub.add_parser("summary")
    m.add_argument("files", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "summary":
        summary(args.files)
        return
    _guard()
    sys.exit(asyncio.run(_run(args)))


if __name__ == "__main__":
    main()
