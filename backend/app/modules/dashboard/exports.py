"""CSV exports (D-060): attendees and orders of one event.

- Streamed: rows are read BATCH at a time (keyset paging) and written out as they come, so a
  large event never sits in memory at once. The stream uses its own database session,
  because the request's session ends before the response body is sent.
- UTF-8 with a BOM, so Excel shows ₹ and names correctly; times in the event's time zone;
  amounts in rupees with two decimals.
- Formula injection: a cell starting with = + - @, a tab or a carriage return would be run as
  a formula by spreadsheet apps, so it gets a leading apostrophe (OWASP's advice).
- Each export is logged (who, which, when; rows written once it finishes) and limited to
  EXPORTS_PER_HOUR per user.
"""

import csv
import io
import uuid
from collections.abc import AsyncIterator, Iterable
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import update

from app.core.db import SessionLocal
from app.modules import identity
from app.modules.booking import reports as booking_reports
from app.modules.dashboard.models import ExportLog
from app.modules.events.reports import ReportEvent
from app.modules.payments import order_ref
from app.modules.tickets import attendees

BATCH = 500
EXPORTS_PER_HOUR = 10
BOM = "﻿"
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")

ATTENDEE_HEADER = [
    "Ticket code",
    "Tier",
    "Ticket status",
    "Checked in at",
    "Checked in by",
    "Buyer name",
    "Buyer email",
    "Order",
    "Order id",
    "Paid at",
]
ORDER_HEADER = [
    "Order",
    "Order id",
    "Status",
    "Buyer name",
    "Buyer email",
    "Tickets",
    "Tiers",
    "Subtotal (₹)",
    "Discount (₹)",
    "Total (₹)",
    "Promo code",
    "Paid at",
    "Refund reason",
]


def safe_cell(value: str) -> str:
    """Defuse a cell a spreadsheet would read as a formula."""
    return "'" + value if value.startswith(_FORMULA_STARTS) else value


def rupees(paise: int) -> str:
    """₹ amounts as plain numbers with two decimals ("998.00"), which spreadsheets sum."""
    return f"{paise // 100}.{paise % 100:02d}"


def local(moment: datetime | None, tz: ZoneInfo) -> str:
    return moment.astimezone(tz).strftime("%Y-%m-%d %H:%M") if moment else ""


def file_name(event: ReportEvent, kind: str, now: datetime) -> str:
    return f"{event.slug}-{kind}-{now.astimezone(ZoneInfo(event.timezone)).date().isoformat()}.csv"


def _lines(rows: Iterable[list[str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    for row in rows:
        writer.writerow([safe_cell(cell) for cell in row])
    return buffer.getvalue()


async def _finish(db_log_id: uuid.UUID, count: int) -> None:
    async with SessionLocal() as db:
        await db.execute(update(ExportLog).where(ExportLog.id == db_log_id).values(row_count=count))
        await db.commit()


async def attendee_csv(event: ReportEvent, log_id: uuid.UUID) -> AsyncIterator[bytes]:
    tz = ZoneInfo(event.timezone)
    yield (BOM + _lines([ATTENDEE_HEADER])).encode()
    count = 0
    after: uuid.UUID | None = None
    async with SessionLocal() as db:
        while True:
            batch = await attendees.attendee_batch(db, event.id, after=after, limit=BATCH)
            if not batch:
                break
            contacts = await identity.emails_for(db, {t.user_id for t in batch})
            scanners = await identity.names_for(
                db, {t.checked_in_by for t in batch if t.checked_in_by}
            )
            paid = await booking_reports.paid_at_for(db, {t.order_id for t in batch})
            await db.commit()  # end the read; nothing stays open while the client reads
            rows = []
            for t in batch:
                buyer = contacts.get(t.user_id)
                rows.append(
                    [
                        t.code,
                        t.tier_name,
                        t.status.value,
                        local(t.checked_in_at, tz),
                        scanners.get(t.checked_in_by, "") if t.checked_in_by else "",
                        buyer.name if buyer else "",
                        buyer.email if buyer else "",
                        order_ref(t.order_id),
                        str(t.order_id),
                        local(paid.get(t.order_id), tz),
                    ]
                )
            count += len(rows)
            yield _lines(rows).encode()
            after = batch[-1].id
            if len(batch) < BATCH:
                break
    await _finish(log_id, count)


async def order_csv(event: ReportEvent, log_id: uuid.UUID) -> AsyncIterator[bytes]:
    tz = ZoneInfo(event.timezone)
    yield (BOM + _lines([ORDER_HEADER])).encode()
    count = 0
    after: uuid.UUID | None = None
    async with SessionLocal() as db:
        while True:
            batch = await booking_reports.order_batch(db, event.id, after=after, limit=BATCH)
            if not batch:
                break
            contacts = await identity.emails_for(db, {o.user_id for o in batch})
            await db.commit()
            rows = []
            for o in batch:
                buyer = contacts.get(o.user_id)
                rows.append(
                    [
                        order_ref(o.id),
                        str(o.id),
                        o.status.value,
                        buyer.name if buyer else "",
                        buyer.email if buyer else "",
                        str(o.tickets),
                        o.tiers,
                        rupees(o.subtotal_paise),
                        rupees(o.discount_paise),
                        rupees(o.total_paise),
                        o.promo_code or "",
                        local(o.paid_at, tz),
                        o.refund_reason or "",
                    ]
                )
            count += len(rows)
            yield _lines(rows).encode()
            after = batch[-1].id
            if len(batch) < BATCH:
                break
    await _finish(log_id, count)
