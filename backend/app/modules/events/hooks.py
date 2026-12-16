"""Cancellation hooks (D-038, D-062).

Cancelling an event must release its pending holds in the same transaction, but the events
module doesn't know about orders. Booking registers a callback here instead, so the
dependency still points one way (booking -> events). This file imports nothing from the
rest of the module, so anything can use it without import cycles.
"""

import uuid
from collections.abc import Awaitable, Callable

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
