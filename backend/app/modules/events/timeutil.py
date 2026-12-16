"""Local wall-clock time in an event's time zone <-> UTC (D-026).

Organisers type "20 Dec, 8:00 PM" for the event's own time zone; we store UTC and return
both, so any screen can show the event's local time.
"""

from datetime import UTC, datetime
from functools import cache
from zoneinfo import ZoneInfo, available_timezones

DEFAULT_TIMEZONE = "Asia/Kolkata"


@cache
def valid_timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def to_utc(local: datetime, tz: str) -> datetime:
    """A naive local time in `tz` as an aware UTC datetime. Aware input is just converted."""
    if local.tzinfo is not None:
        return local.astimezone(UTC)
    return local.replace(tzinfo=ZoneInfo(tz)).astimezone(UTC)


def to_local(moment: datetime, tz: str) -> datetime:
    """An aware datetime as naive local wall-clock time in `tz` (seconds dropped)."""
    return moment.astimezone(ZoneInfo(tz)).replace(tzinfo=None, second=0, microsecond=0)


def now_utc() -> datetime:
    return datetime.now(UTC)


def event_when(moment: datetime, tz: str) -> str:
    """ "Sun, 20 Dec 2026 · 7:30 PM IST": the event's own time zone, named."""
    local = moment.astimezone(ZoneInfo(tz))
    hour = local.strftime("%I").lstrip("0")
    return f"{local:%a}, {local.day} {local:%b %Y} · {hour}:{local:%M %p} {local:%Z}"
