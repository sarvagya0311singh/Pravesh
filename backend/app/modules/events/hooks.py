"""Cancellation hooks (D-038, D-062), seat-release hooks (D-067) and change hooks
(Milestone 11).

Cancelling an event must release its pending holds in the same transaction, but the events
module doesn't know about orders. Booking registers a callback here instead, so the
dependency still points one way (booking -> events). This file imports nothing from the
rest of the module, so anything can use it without import cycles.
"""

import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

CancelHook = Callable[[AsyncSession, uuid.UUID], Awaitable[object]]
_cancel_hooks: list[CancelHook] = []
_committed_hooks: list[CancelHook] = []


def on_event_cancelled(hook: CancelHook) -> CancelHook:
    """Register `hook(db, event_id)`; it runs inside the cancelling transaction."""
    if hook not in _cancel_hooks:
        _cancel_hooks.append(hook)
    return hook


async def run_cancel_hooks(db: AsyncSession, event_id: uuid.UUID) -> None:
    for hook in _cancel_hooks:
        await hook(db, event_id)


def after_event_cancelled(hook: CancelHook) -> CancelHook:
    """Register `hook(db, event_id)` to run after the cancellation committed, for work that
    must not happen inside it (queueing refund jobs and emails, D-062). It must be safe to
    run again: a lost run is caught up by the payments reconcile cron."""
    if hook not in _committed_hooks:
        _committed_hooks.append(hook)
    return hook


async def run_committed_hooks(db: AsyncSession, event_id: uuid.UUID) -> None:
    for hook in _committed_hooks:
        await hook(db, event_id)


SeatsHook = Callable[[Mapping[uuid.UUID, int]], Awaitable[object]]
_seat_hooks: list[SeatsHook] = []


def on_seats_released(hook: SeatsHook) -> SeatsHook:
    """Register `hook(quantities)` (tier id -> seats), called whenever seats go back on sale:
    expired or cancelled holds, and refunds before the event. Booking's fast gate (D-067)
    uses it to give the seats back to its Redis counters. A hook must never raise."""
    if hook not in _seat_hooks:
        _seat_hooks.append(hook)
    return hook


async def run_seat_hooks(quantities: Mapping[uuid.UUID, int]) -> None:
    returned = {tier_id: q for tier_id, q in quantities.items() if q > 0}
    if returned:
        for hook in _seat_hooks:
            await hook(returned)


@dataclass(frozen=True)
class EventChange:
    """A published event's date, time or place really changed (Milestone 11).

    `change_id` is new for every save, so two separate changes are two emails. `payload` is
    what the email shows (the old and new values, in the event's time zone, and the current
    details), captured by the events module (D-052)."""

    change_id: uuid.UUID
    event_id: uuid.UUID
    payload: dict[str, Any]


ChangeHook = Callable[[AsyncSession, EventChange], Awaitable[object]]
HolderCounter = Callable[[AsyncSession, uuid.UUID], Awaitable[int]]
_change_hooks: list[ChangeHook] = []
_holder_counters: list[HolderCounter] = []


def on_event_changed(hook: ChangeHook) -> ChangeHook:
    """Register `hook(db, change)`; it runs inside the saving transaction (the tickets module
    queues the "event changed" emails here)."""
    if hook not in _change_hooks:
        _change_hooks.append(hook)
    return hook


async def run_change_hooks(db: AsyncSession, change: EventChange) -> None:
    for hook in _change_hooks:
        await hook(db, change)


def counts_ticket_holders(counter: HolderCounter) -> HolderCounter:
    """Register `counter(db, event_id)`: how many people a change email would reach."""
    if counter not in _holder_counters:
        _holder_counters.append(counter)
    return counter


async def count_ticket_holders(db: AsyncSession, event_id: uuid.UUID) -> int:
    return sum([await counter(db, event_id) for counter in _holder_counters])
