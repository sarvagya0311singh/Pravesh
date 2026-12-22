""" "Add to calendar" (Milestone 11): an iCalendar (RFC 5545) file for one ticket's event.

- Times are UTC (`...Z`), so every calendar app shows them in its own zone.
- The UID is made from the event id, so downloading again (after a reschedule, say)
  updates the same calendar entry instead of adding a second one.
- Text values escape backslashes, commas, semicolons and new lines, and lines longer than
  75 octets are folded (CRLF + space) without splitting a UTF-8 character.
"""

import uuid
from datetime import UTC, datetime

MAX_OCTETS = 75


def escape(text: str) -> str:
    """An RFC 5545 TEXT value."""
    return (
        text.replace("\\", "\\\\")
        .replace(";", r"\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\r", "\\n")
        .replace("\n", "\\n")
    )


def fold(line: str) -> str:
    """Split a content line into pieces of at most 75 octets; each continuation starts with
    a space (which counts towards its 75)."""
    pieces: list[str] = []
    current, size, limit = "", 0, MAX_OCTETS
    for char in line:
        width = len(char.encode())
        if size + width > limit:
            pieces.append(current)
            current, size, limit = "", 0, MAX_OCTETS - 1
        current += char
        size += width
    pieces.append(current)
    return "\r\n ".join(pieces)


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def build_ics(
    *,
    event_id: uuid.UUID,
    title: str,
    starts_at: datetime,
    ends_at: datetime,
    venue_name: str,
    venue_address: str,
    city: str,
    ticket_url: str,
    code: str,
    tier_name: str,
    now: datetime,
) -> str:
    location = ", ".join(part.strip() for part in (venue_name, venue_address, city) if part.strip())
    description = f"{tier_name} ticket, code {code}.\nShow your ticket at the door: {ticket_url}"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Pravesh//Tickets//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:event-{event_id}@pravesh",
        f"DTSTAMP:{_utc(now)}",
        f"DTSTART:{_utc(starts_at)}",
        f"DTEND:{_utc(ends_at)}",
        f"SUMMARY:{escape(title)}",
        f"LOCATION:{escape(location)}",
        f"DESCRIPTION:{escape(description)}",
        f"URL:{ticket_url}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(fold(line) + "\r\n" for line in lines)
