"""Turn a notification into an email (D-050, D-051): Jinja2 templates with autoescape on, an
HTML part (inline styles and tables, which email clients understand) and a plain-text part.
QR codes are PNGs made here with segno and attached inline (`cid:`)."""

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import segno
from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.modules.notify.models import NotificationKind
from app.modules.notify.senders import EmailMessage, InlineImage

TEMPLATES = Path(__file__).parent / "templates"


def rupees(paise: int) -> str:
    """₹ with Indian digit grouping, paise only when not whole (DESIGN.md content rules)."""
    whole, rest = divmod(int(paise), 100)
    digits = str(whole)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join([*groups, tail])
    return f"₹{digits}" + (f".{rest:02d}" if rest else "")


_html = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=select_autoescape(enabled_extensions=("html",), default_for_string=True),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
_text = Environment(
    loader=FileSystemLoader(TEMPLATES),
    autoescape=False,  # plain text: nothing is interpreted as markup
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
for _env in (_html, _text):
    _env.filters["rupees"] = rupees


REFUND_REASONS = {
    "seats_gone": (
        "Your payment reached us after your seat hold had ended, and by then the seats had "
        "been taken by someone else, so we couldn't confirm your order."
    ),
    "event_cancelled": "Your payment reached us after the event had been cancelled.",
    "extra_payment": (
        "We received a second payment for an order you had already paid for. Your tickets "
        "are still valid; this refund is only for the extra payment."
    ),
    # Milestone 9 (D-061, D-062): refunds decided by the organiser.
    "organiser_refund": (
        "The organiser refunded your order. Your tickets for it are no longer valid."
    ),
    "event_cancelled_refund": (
        "The organiser cancelled this event, so we're refunding your order in full. Your "
        "tickets for it are no longer valid."
    ),
}


def qr_png(text: str) -> bytes:
    """A QR code PNG with a quiet zone, black on white, large enough to scan from a screen."""
    buffer = io.BytesIO()
    segno.make_qr(text, error="m").save(
        buffer, kind="png", scale=8, border=4, dark="#000000", light="#FFFFFF"
    )
    return buffer.getvalue()


@dataclass(frozen=True)
class Contact:
    email: str
    name: str


def _subject(kind: NotificationKind, data: dict[str, Any]) -> str:
    match kind:
        case NotificationKind.TICKET_CONFIRMATION:
            return f"Your tickets for {data['event']['title']}"
        case NotificationKind.REFUND_NOTICE:
            return f"Your refund for {data['event_title']} is on its way"
        case NotificationKind.VERIFY_EMAIL:
            return "Verify your email for Pravesh"
        case NotificationKind.PASSWORD_RESET:
            return "Reset your Pravesh password"
        case NotificationKind.STAFF_INVITE:
            return f"Help check in guests at {data['event_title']}"
        case NotificationKind.EVENT_CHANGED:
            return f"Change to {data['event']['title']}: new {_changed_words(data)}"
        case NotificationKind.TICKET_RESEND:
            return f"Your tickets for {data['event']['title']} (sent again)"
        case NotificationKind.EVENT_REMINDER:
            return f"Reminder: {data['event']['title']} is coming up"


def _changed_words(data: dict[str, Any]) -> str:
    """ "date and time", "venue", or "date, time and venue" for the subject line."""
    fields = {c["field"] for c in data["changes"]}
    when = bool(fields & {"starts", "ends"})
    where = bool(fields & {"venue_name", "venue_address", "city"})
    if when and where:
        return "date, time and venue"
    return "date and time" if when else "venue" if where else "details"


def build(
    kind: NotificationKind, payload: dict[str, Any], contact: Contact, *, idempotency_key: str
) -> EmailMessage:
    data: dict[str, Any] = {"name": contact.name, **payload}
    images: list[InlineImage] = []
    if kind in (NotificationKind.TICKET_CONFIRMATION, NotificationKind.TICKET_RESEND):
        tickets = []
        for index, ticket in enumerate(data["tickets"], start=1):
            content_id = f"ticket-{index}"
            images.append(InlineImage(content_id, f"{content_id}.png", qr_png(ticket["token"])))
            tickets.append({**ticket, "content_id": content_id})
        data["tickets"] = tickets
    if kind == NotificationKind.REFUND_NOTICE:
        data["explanation"] = REFUND_REASONS.get(
            str(data.get("reason")), "We couldn't confirm your order."
        )
        data.setdefault("note", None)  # the organiser's reason, shown as their words
    data["subject"] = _subject(kind, data)
    return EmailMessage(
        to=contact.email,
        subject=data["subject"],
        html=_html.get_template(f"{kind.value}.html").render(data),
        text=_text.get_template(f"{kind.value}.txt").render(data),
        images=images,
        tag=kind.value,
        idempotency_key=idempotency_key,
    )
