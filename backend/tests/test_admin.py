"""Minimal admin (Milestone 9, D-063): users (search, suspend, reactivate), all events, and
the "needs attention" list."""

import asyncio
import uuid

import pytest
import respx
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.core.errors import ConflictError
from app.modules.identity import admin as identity_admin
from app.modules.identity.models import User
from app.modules.notify.models import Notification, NotificationStatus
from app.modules.payments.models import Payment
from tests.conftest import PASSWORD, ClientFactory
from tests.test_refunds import (
    organiser_event,
    paid,
    refund,
    refunded_by_job,
    send_refund_webhook,
)
from tests.test_tickets import user_id_of


async def email_of(client: AsyncClient) -> str:
    return str((await client.get("/api/auth/me")).json()["email"])


async def test_only_admins_reach_the_admin_api(make_client: ClientFactory) -> None:
    some_id = uuid.uuid4()
    gets = ["/api/admin/users?q=a", "/api/admin/events", "/api/admin/attention"]
    posts = [f"/api/admin/users/{some_id}/suspend", f"/api/admin/users/{some_id}/reactivate"]
    for role, expected in (("organiser", 403), ("buyer", 403), ("anon", 401)):
        client = await make_client(role)
        for url in gets:
            assert (await client.get(url)).status_code == expected, (role, url)
        for url in posts:
            assert (await client.post(url)).status_code == expected, (role, url)


async def test_admins_search_users_by_email_or_name(make_client: ClientFactory) -> None:
    admin = await make_client("admin")
    buyer = await make_client("buyer")
    buyer_id = await user_id_of(buyer)
    async with SessionLocal() as db:
        from app.modules.identity.models import User

        await db.execute(update(User).where(User.id == buyer_id).values(name="Meera Iyer"))
        await db.commit()

    by_name = (await admin.get("/api/admin/users", params={"q": "meera"})).json()
    assert [u["id"] for u in by_name["items"]] == [str(buyer_id)]
    found = by_name["items"][0]
    assert found["email"] == await email_of(buyer)
    assert (found["role"], found["is_active"]) == ("buyer", True)

    by_email = (await admin.get("/api/admin/users", params={"q": await email_of(buyer)})).json()
    assert [u["id"] for u in by_email["items"]] == [str(buyer_id)]
    assert (await admin.get("/api/admin/users", params={"q": "_"})).json()["items"] == []


async def test_suspending_logs_out_everywhere_and_blocks_login(
    make_client: ClientFactory,
) -> None:
    admin = await make_client("admin")
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    buyer_id = await user_id_of(buyer)

    resp = await admin.post(f"/api/admin/users/{buyer_id}/suspend")
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_active"] is False

    assert (await buyer.get("/api/auth/me")).status_code == 401  # this session is gone
    login = {"email": email, "password": PASSWORD}
    fresh = await make_client("anon")
    assert (await fresh.post("/api/auth/login", json=login)).status_code == 401

    assert (await admin.post(f"/api/admin/users/{buyer_id}/reactivate")).json()["is_active"]
    assert (await fresh.post("/api/auth/login", json=login)).status_code == 200


async def test_admins_cannot_suspend_themselves(make_client: ClientFactory) -> None:
    admin = await make_client("admin")
    resp = await admin.post(f"/api/admin/users/{await user_id_of(admin)}/suspend")
    assert resp.status_code == 409
    assert (await admin.get("/api/auth/me")).status_code == 200
    assert (await admin.post(f"/api/admin/users/{uuid.uuid4()}/suspend")).status_code == 404


async def test_the_last_active_admin_can_never_be_suspended(make_client: ClientFactory) -> None:
    first = await make_client("admin")
    second = await make_client("admin")
    first_id, second_id = await user_id_of(first), await user_id_of(second)

    # The second admin is suspended while their own request (already past the login check)
    # is about to suspend the first one: the first is now the last active admin.
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == second_id).values(is_active=False))
        await db.commit()
    async with SessionLocal() as db:
        with pytest.raises(ConflictError, match="last active admin"):
            await identity_admin.set_active(db, first_id, active=False, by=second_id)

    async with SessionLocal() as db:
        assert (await db.get(User, first_id)).is_active  # type: ignore[union-attr]


async def test_two_admins_suspending_each_other_at_once_leave_one(
    make_client: ClientFactory,
) -> None:
    """Admin B suspends admin A while A's own request, suspending B, is mid-way (it holds the
    admins' row locks). B's request waits for it, then sees A is the last admin."""
    first = await make_client("admin")
    second = await make_client("admin")
    first_id, second_id = await user_id_of(first), await user_id_of(second)

    async def suspend(target: uuid.UUID, by: uuid.UUID) -> str:
        async with SessionLocal() as db:
            try:
                await identity_admin.set_active(db, target, active=False, by=by)
            except ConflictError:
                return "refused"
            return "suspended"

    async with SessionLocal() as a_request:  # A's request, after its own check
        await a_request.execute(
            select(User.id).where(User.role == "admin", User.is_active.is_(True)).with_for_update()
        )
        b_request = asyncio.create_task(suspend(first_id, by=second_id))
        await asyncio.sleep(0.3)
        assert not b_request.done()  # waits on the admins' locks
        await a_request.execute(update(User).where(User.id == second_id).values(is_active=False))
        await a_request.commit()

    assert await b_request == "refused"
    async with SessionLocal() as db:
        active = (
            await db.scalars(select(User.id).where(User.role == "admin", User.is_active.is_(True)))
        ).all()
    assert active == [first_id]


async def test_suspending_another_admin_is_fine_while_one_remains(
    make_client: ClientFactory,
) -> None:
    first = await make_client("admin")
    second = await make_client("admin")
    resp = await first.post(f"/api/admin/users/{await user_id_of(second)}/suspend")
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False


async def test_admins_list_all_events_with_organiser_and_status(
    make_client: ClientFactory,
) -> None:
    admin = await make_client("admin")
    organiser = await make_client("organiser")
    event, _ = await organiser_event(organiser)

    data = (await admin.get("/api/admin/events")).json()
    (row,) = [e for e in data["items"] if e["id"] == str(event.id)]
    assert row["organiser_name"] == "Organiser"
    assert row["status"] == "published"
    assert row["title"] == event.title


async def test_needs_attention_lists_reviews_failed_refunds_and_failed_emails(
    make_client: ClientFactory,
    server: AsyncClient,
    rzp: respx.MockRouter,
    refunds: list[uuid.UUID],
) -> None:
    admin = await make_client("admin")
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)

    reviewed, review_payment = await paid(event, [(tier, 1)])
    async with SessionLocal() as db:
        await db.execute(
            update(Payment)
            .where(Payment.id == review_payment.id)
            .values(review_note="amount 100 paise instead of the order total 49900")
        )
        await db.commit()

    failed_order, failed_payment = await paid(event, [(tier, 1)])
    await refund(organiser, event.id, failed_order.id)
    await refunded_by_job(rzp, refunds, failed_payment, "rfnd_admin")
    await send_refund_webhook(server, "refund.failed", failed_payment, "rfnd_admin")

    async with SessionLocal() as db:
        note = await db.get(Notification, (await _any_notification()))
        assert note is not None
        note.status = NotificationStatus.FAILED
        note.last_error = "resend 403: only your own address"
        await db.commit()

    data = (await admin.get("/api/admin/attention")).json()
    (review,) = data["payment_reviews"]
    assert review["payment_id"] == str(review_payment.id)
    assert review["order_id"] == str(reviewed.id)
    assert "amount" in review["review_note"]
    (failed,) = data["failed_refunds"]
    assert failed["order_id"] == str(failed_order.id)
    assert failed["event_title"] == event.title
    (email,) = data["failed_emails"]
    assert email["last_error"].startswith("resend 403")
    assert email["kind"]


async def _any_notification() -> uuid.UUID:
    from sqlalchemy import select

    async with SessionLocal() as db:
        note_id = await db.scalar(select(Notification.id).limit(1))
    assert note_id is not None
    return note_id
