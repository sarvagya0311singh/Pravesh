"""Cancellation hook (D-038).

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


def on_event_cancelled(hook: CancelHook) -> CancelHook:
    """Register `hook(db, event_id)`; it runs inside the cancelling transaction."""
    if hook not in _cancel_hooks:
        _cancel_hooks.append(hook)
    return hook


async def run_cancel_hooks(db: AsyncSession, event_id: uuid.UUID) -> None:
    for hook in _cancel_hooks:
        await hook(db, event_id)
