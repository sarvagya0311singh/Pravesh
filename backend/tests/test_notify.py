"""Email outbox (Milestone 7, D-050, D-051): queued in the business transaction, sent once,
retried with backoff, rendered safely. Resend is never called for real (respx answers)."""

import asyncio
import base64
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.modules.notify import service as notify
from app.modules.notify.models import Notification, NotificationKind, NotificationStatus
from app.modules.notify.senders import (
    EmailError,
    EmailMessage,
    OutboxFileSender,
    ResendSender,
)
from tests.test_booking import make_users
from tests.test_tickets import paid_order

RESEND = "https://api.resend.com"
T0 = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


class FakeSender:
    """Records what would be sent. `fail` makes it raise; `delay` keeps the send busy."""

    def __init__(self, *, fail: EmailError | None = None, delay: float = 0) -> None:
        self.sent: list[EmailMessage] = []
        self.fail = fail
        self.delay = delay

    async def send(self, message: EmailMessage) -> str:
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail is not None:
            raise self.fail
        self.sent.append(message)
        return f"fake-{len(self.sent)}"


@pytest.fixture
def sender(monkeypatch: pytest.MonkeyPatch) -> FakeSender:
    fake = FakeSender()
    monkeypatch.setattr(notify, "get_sender", lambda: fake)
    return fake


async def queue_one(
    kind: NotificationKind = NotificationKind.VERIFY_EMAIL, payload: dict[str, Any] | None = None
) -> uuid.UUID:
    (user_id,) = await make_users(1)
    async with SessionLocal() as db:
        note_id = await notify.queue(
            db,
            kind,
            user_id=user_id,
            ref_id=uuid.uuid4(),
            payload=payload or {"name": "Asha", "link": "http://localhost:5180/verify-email?t=x"},
        )
        await db.commit()
    assert note_id is not None
    return note_id


async def row(note_id: uuid.UUID) -> Notification:
    async with SessionLocal() as db:
        found = await db.get(Notification, note_id)
    assert found is not None
    return found


# --- Queueing -----------------------------------------------------------------------------


async def test_the_same_email_is_never_queued_twice() -> None:
    (user_id,) = await make_users(1)
    ref = uuid.uuid4()
    async with SessionLocal() as db:
        first = await notify.queue(
            db, NotificationKind.REFUND_NOTICE, user_id=user_id, ref_id=ref, payload={}
        )
        second = await notify.queue(
            db, NotificationKind.REFUND_NOTICE, user_id=user_id, ref_id=ref, payload={}
        )
        await db.commit()
    assert first is not None
    assert second is None
    async with SessionLocal() as db:
        rows = (await db.scalars(select(Notification).where(Notification.ref_id == ref))).all()
    assert len(rows) == 1


async def test_a_rolled_back_change_queues_nothing(deliveries: list[uuid.UUID]) -> None:
    (user_id,) = await make_users(1)
    async with SessionLocal() as db:
        await notify.queue(
            db, NotificationKind.REFUND_NOTICE, user_id=user_id, ref_id=uuid.uuid4(), payload={}
        )
        await db.rollback()
        await notify.send_soon(db)
    assert deliveries == []
    async with SessionLocal() as db:
        assert (await db.scalars(select(Notification))).all() == []


async def test_after_commit_a_delivery_job_is_queued(deliveries: list[uuid.UUID]) -> None:
    (user_id,) = await make_users(1)
    async with SessionLocal() as db:
        note_id = await notify.queue(
            db, NotificationKind.REFUND_NOTICE, user_id=user_id, ref_id=uuid.uuid4(), payload={}
        )
        await db.commit()
        await notify.send_soon(db)
        await notify.send_soon(db)  # a second call sends nothing new
    assert deliveries == [note_id]


async def test_paying_queues_one_ticket_email_and_its_delivery(
    deliveries: list[uuid.UUID],
) -> None:
    order, _ = await paid_order(2)
    async with SessionLocal() as db:
        (note,) = (
            await db.scalars(select(Notification).where(Notification.ref_id == order.id))
        ).all()
    assert note.kind == NotificationKind.TICKET_CONFIRMATION
    assert note.user_id == order.user_id
    assert note.status == NotificationStatus.PENDING


# --- Delivering ---------------------------------------------------------------------------


async def test_deliver_sends_once_and_marks_sent(sender: FakeSender) -> None:
    note_id = await queue_one()
    async with SessionLocal() as db:
        assert await notify.deliver(db, note_id, now=T0) is True
    async with SessionLocal() as db:
        assert await notify.deliver(db, note_id, now=T0) is False  # already sent
    assert len(sender.sent) == 1
    sent = await row(note_id)
    assert sent.status == NotificationStatus.SENT
    assert sent.sent_at is not None
    assert sent.attempts == 1
    assert sender.sent[0].idempotency_key == f"notification-{note_id}"


async def test_the_job_and_the_cron_together_send_once(monkeypatch: pytest.MonkeyPatch) -> None:
    for _ in range(5):
        slow = FakeSender(delay=0.05)
        monkeypatch.setattr(notify, "get_sender", lambda s=slow: s)
        note_id = await queue_one()

        async def by_job(nid: uuid.UUID = note_id) -> None:
            async with SessionLocal() as db:
                await notify.deliver(db, nid, now=T0)

        async def by_cron() -> None:
            async with SessionLocal() as db:
                await notify.deliver_due(db, now=T0 + timedelta(minutes=1))

        await asyncio.gather(by_job(), by_cron(), by_cron(), by_job())

        assert len(slow.sent) == 1
        assert (await row(note_id)).status == NotificationStatus.SENT


async def test_a_failing_sender_retries_with_backoff_then_gives_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken = FakeSender(fail=EmailError("Resend answered 503", retryable=True))
    monkeypatch.setattr(notify, "get_sender", lambda: broken)
    note_id = await queue_one()

    async with SessionLocal() as db:
        assert await notify.deliver(db, note_id, now=T0) is False
    first = await row(note_id)
    assert (first.status, first.attempts) == (NotificationStatus.PENDING, 1)
    assert first.last_error == "Resend answered 503"
    assert first.next_attempt_at == T0 + notify.BACKOFF[0]

    # Not due yet: the cron leaves it alone.
    async with SessionLocal() as db:
        assert await notify.deliver_due(db, now=T0 + notify.BACKOFF[0] - timedelta(seconds=1)) == 0
    assert (await row(note_id)).attempts == 1

    now = T0
    for attempt in range(2, notify.MAX_ATTEMPTS + 1):
        now = (await row(note_id)).next_attempt_at
        async with SessionLocal() as db:
            await notify.deliver_due(db, now=now)
        current = await row(note_id)
        assert current.attempts == attempt
        if attempt < notify.MAX_ATTEMPTS:
            assert current.status == NotificationStatus.PENDING
            assert current.next_attempt_at == now + notify.BACKOFF[attempt - 1]

    final = await row(note_id)
    assert final.status == NotificationStatus.FAILED
    assert final.attempts == notify.MAX_ATTEMPTS
    async with SessionLocal() as db:  # failed rows are never picked up again
        assert await notify.deliver_due(db, now=now + timedelta(days=1)) == 0


async def test_a_permanent_error_fails_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    refused = FakeSender(fail=EmailError("Resend answered 403", retryable=False))
    monkeypatch.setattr(notify, "get_sender", lambda: refused)
    note_id = await queue_one()
    async with SessionLocal() as db:
        await notify.deliver(db, note_id, now=T0)
    failed = await row(note_id)
    assert (failed.status, failed.attempts) == (NotificationStatus.FAILED, 1)


async def test_auth_links_are_wiped_once_sent(sender: FakeSender) -> None:
    note_id = await queue_one(
        NotificationKind.PASSWORD_RESET,
        {"name": "Asha", "link": "http://localhost:5180/reset-password?token=secret-token"},
    )
    async with SessionLocal() as db:
        await notify.deliver(db, note_id, now=T0)
    assert "secret-token" in sender.sent[0].html
    assert "secret-token" in sender.sent[0].text
    assert (await row(note_id)).payload is None


async def test_the_cron_job_sends_due_rows(sender: FakeSender) -> None:
    from app.modules.notify import jobs

    ids = [await queue_one() for _ in range(3)]
    assert await jobs.send_pending_notifications({}) == 3
    assert len(sender.sent) == 3
    assert {(await row(i)).status for i in ids} == {NotificationStatus.SENT}
    assert await jobs.deliver_notification({}, str(ids[0])) is False


# --- Rendering ----------------------------------------------------------------------------


async def test_ticket_email_has_codes_qr_images_and_the_local_time(
    sender: FakeSender,
) -> None:
    order, issued = await paid_order(2)
    async with SessionLocal() as db:
        note_id = await db.scalar(select(Notification.id).where(Notification.ref_id == order.id))
    assert note_id is not None

    async with SessionLocal() as db:
        await notify.deliver(db, note_id, now=T0)
    (message,) = sender.sent
    assert message.to.endswith("@example.com")
    assert "Stand-up Night" in message.subject
    for ticket in issued:
        shown = f"{ticket.code[:4]}-{ticket.code[4:]}"
        assert shown in message.html
        assert shown in message.text
    assert len(message.images) == 2
    for image in message.images:
        assert f"cid:{image.content_id}" in message.html
        assert image.data.startswith(b"\x89PNG")
        assert image.content_type == "image/png"
    assert "/tickets" in message.html
    assert "View your tickets" in message.html
    assert "The Habitat" in message.html


def test_event_time_is_shown_in_the_event_time_zone() -> None:
    from app.modules.tickets import service as tickets

    moment = datetime(2026, 12, 20, 14, 0, tzinfo=UTC)
    assert tickets.event_when(moment, "Asia/Kolkata") == "Sun, 20 Dec 2026 · 7:30 PM IST"
    assert tickets.event_when(moment, "Europe/London") == "Sun, 20 Dec 2026 · 2:00 PM GMT"


async def test_templates_escape_what_people_typed(sender: FakeSender) -> None:
    note_id = await queue_one(
        NotificationKind.REFUND_NOTICE,
        {
            "event_title": '<script>alert("x")</script> Night',
            "amount_paise": 99800,
            "order_ref": "ABCD1234",
            "reason": "seats_gone",
        },
    )
    async with SessionLocal() as db:
        await notify.deliver(db, note_id, now=T0)
    (message,) = sender.sent
    assert "<script>" not in message.html
    assert "&lt;script&gt;" in message.html
    assert "₹998" in message.html
    assert "₹998" in message.text
    assert "few days" in message.text


# --- Senders ------------------------------------------------------------------------------


def _message(**over: Any) -> EmailMessage:
    from app.modules.notify.senders import InlineImage

    fields: dict[str, Any] = {
        "to": "buyer@example.com",
        "subject": "Your tickets",
        "html": '<p>Code ABCD-EFGH</p><img src="cid:ticket-1" alt="QR">',
        "text": "Code ABCD-EFGH",
        "images": [InlineImage("ticket-1", "ticket-1.png", b"\x89PNG fake", "image/png")],
        "tag": "ticket_confirmation",
        "idempotency_key": "notification-123",
    }
    return EmailMessage(**{**fields, **over})


async def test_outbox_sender_writes_a_viewable_html_file(tmp_path: Path) -> None:
    sender = OutboxFileSender(tmp_path)
    await sender.send(_message())
    (html_file,) = await asyncio.to_thread(lambda: list(tmp_path.glob("*.html")))
    content = html_file.read_text(encoding="utf-8")
    assert "ABCD-EFGH" in content
    assert "cid:ticket-1" not in content  # swapped so the file opens in a browser
    assert "data:image/png;base64," + base64.b64encode(b"\x89PNG fake").decode() in content
    assert "Your tickets" in content and "buyer@example.com" in content
    assert "ticket_confirmation" in html_file.name
    (text_file,) = await asyncio.to_thread(lambda: list(tmp_path.glob("*.txt")))
    assert "ABCD-EFGH" in text_file.read_text(encoding="utf-8")


def test_without_a_resend_key_emails_go_to_the_outbox(monkeypatch: pytest.MonkeyPatch) -> None:
    assert isinstance(notify.get_sender(), OutboxFileSender)
    monkeypatch.setenv("RESEND_API_KEY", "re_test_123")
    get_settings.cache_clear()
    try:
        assert isinstance(notify.get_sender(), ResendSender)
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


async def test_resend_sender_posts_the_documented_request() -> None:
    with respx.mock(base_url=RESEND) as resend:
        route = resend.post("/emails").respond(json={"id": "49a3999c-0ce1"})
        sender = ResendSender(api_key="re_test_123", sender="Pravesh <onboarding@resend.dev>")
        assert await sender.send(_message()) == "49a3999c-0ce1"

    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer re_test_123"
    assert request.headers["Idempotency-Key"] == "notification-123"
    assert request.headers["User-Agent"].startswith("pravesh/")
    sent = json.loads(request.content)
    assert sent["from"] == "Pravesh <onboarding@resend.dev>"
    assert sent["to"] == ["buyer@example.com"]
    assert sent["subject"] == "Your tickets"
    assert sent["text"] == "Code ABCD-EFGH"
    (attachment,) = sent["attachments"]
    assert attachment["content_id"] == "ticket-1"
    assert attachment["filename"] == "ticket-1.png"
    assert attachment["content_type"] == "image/png"
    assert base64.b64decode(attachment["content"]) == b"\x89PNG fake"
    assert sent["tags"] == [{"name": "kind", "value": "ticket_confirmation"}]


@pytest.mark.parametrize(
    ("status", "retryable"),
    [(429, True), (500, True), (503, True), (409, True), (400, False), (403, False), (422, False)],
)
async def test_resend_errors_say_whether_to_retry(status: int, retryable: bool) -> None:
    with respx.mock(base_url=RESEND) as resend:
        resend.post("/emails").respond(status, json={"name": "x", "message": "nope"})
        sender = ResendSender(api_key="re_test_123", sender="Pravesh <onboarding@resend.dev>")
        with pytest.raises(EmailError) as caught:
            await sender.send(_message())
    assert caught.value.retryable is retryable
    assert "re_test_123" not in str(caught.value)


async def test_resend_timeouts_are_retried() -> None:
    with respx.mock(base_url=RESEND) as resend:
        resend.post("/emails").mock(side_effect=httpx.ConnectTimeout("slow"))
        sender = ResendSender(api_key="re_test_123", sender="Pravesh <onboarding@resend.dev>")
        with pytest.raises(EmailError) as caught:
            await sender.send(_message())
    assert caught.value.retryable is True


def test_message_ids_are_safe_for_resend_headers() -> None:
    key = f"notification-{uuid.uuid4()}"
    assert 1 <= len(key) <= 256
    assert re.match(r"^[a-z0-9-]+$", key)
