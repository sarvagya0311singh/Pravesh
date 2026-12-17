"""The Redis fast gate in front of seat reservation (D-067, D-014 step 2).

Each tier on sale has a counter in Redis, `gate:tier:<id>`, holding roughly how many seats are
left. Before a checkout runs its Postgres transaction, one atomic Lua script checks every
tier of the request and, only if all have enough, takes the seats from the counters:

- enough everywhere -> PASSED: the counters went down, and the normal Postgres transaction
  runs. Postgres still decides (D-035); if it says no, or anything fails, the seats are given
  back to the counters.
- not enough somewhere -> SOLD_OUT: the request is answered "sold out" without running the
  reservation transaction. This is what spares Postgres when a show sells out.
- a counter is missing, the gate is switched off, or Redis is slow or down -> SKIPPED: the
  request goes straight to Postgres, exactly as without a gate.

So the gate can never oversell; at worst a drifted counter says "sold out" a little early,
until `resync` (every 30 seconds, from Postgres) puts it right. Counters drift upwards in
harmless ways (a release whose transaction rolls back, a late payment retaking seats), which
only lets more requests through to Postgres.

Seats come back to the counters on every release: expired and cancelled holds and unsold
refunds (the events module calls `give_back` through its seat-release hook). Counters are
only ever created by `resync`, with a short TTL, so a tier that stops selling disappears.
"""

import asyncio
import logging
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.events import inventory

logger = logging.getLogger(__name__)

PREFIX = "gate:tier:"
TTL_SECONDS = 120  # resync refreshes every 30 seconds; a tier that stops selling expires
# A slow Redis must never slow checkout down: the gate's own connections give up on a
# socket wait after SOCKET_TIMEOUT_SECONDS, and the whole call is capped at TIMEOUT_SECONDS
# (generous, so a burst of requests queuing on the event loop isn't mistaken for a dead
# Redis). Either way the request goes to Postgres instead.
SOCKET_TIMEOUT_SECONDS = 0.5
TIMEOUT_SECONDS = 2.0

# Returns {status, left_1, left_2, ...}: status 1 = taken, 0 = not enough, -1 = a counter
# is missing (nothing is changed unless every tier has enough).
_TAKE = """
local left = {}
for i, key in ipairs(KEYS) do
  local value = redis.call('GET', key)
  if not value then return {-1} end
  left[i] = tonumber(value)
end
for i = 1, #KEYS do
  if left[i] < tonumber(ARGV[i]) then
    local out = {0}
    for j = 1, #KEYS do out[j + 1] = left[j] end
    return out
  end
end
local out = {1}
for i, key in ipairs(KEYS) do out[i + 1] = redis.call('DECRBY', key, ARGV[i]) end
return out
"""

# Adds seats back, but never creates a counter (only resync does, from Postgres).
_GIVE_BACK = """
for i, key in ipairs(KEYS) do
  if redis.call('EXISTS', key) == 1 then redis.call('INCRBY', key, ARGV[i]) end
end
return 1
"""


class GateState(StrEnum):
    PASSED = "passed"
    SOLD_OUT = "sold_out"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class GateResult:
    state: GateState
    taken: dict[uuid.UUID, int] = field(default_factory=dict)  # what to give back on failure
    left: dict[uuid.UUID, int] = field(default_factory=dict)  # the counters, when sold out


_gate_client: Redis | None = None


def _client() -> Redis:
    """The gate's Redis connection (a function, so tests can point it at a dead server)."""
    global _gate_client
    if _gate_client is None:
        _gate_client = Redis.from_url(
            get_settings().redis_url,
            decode_responses=True,
            socket_timeout=SOCKET_TIMEOUT_SECONDS,
            socket_connect_timeout=SOCKET_TIMEOUT_SECONDS,
        )
    return _gate_client


async def close() -> None:
    """Close the gate's connections (app shutdown)."""
    global _gate_client
    if _gate_client is not None:
        await _gate_client.aclose()
        _gate_client = None


def key(tier_id: uuid.UUID) -> str:
    return f"{PREFIX}{tier_id}"


def _wanted(quantities: Mapping[uuid.UUID, int]) -> list[tuple[uuid.UUID, int]]:
    return sorted((t, q) for t, q in quantities.items() if q > 0)


async def take(quantities: Mapping[uuid.UUID, int]) -> GateResult:
    """Ask the gate for these seats (tier id -> quantity). Never raises."""
    wanted = _wanted(quantities)
    if not wanted or not get_settings().redis_gate_enabled:
        return GateResult(GateState.SKIPPED)
    keys = [key(t) for t, _ in wanted]
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            reply = await _client().eval(_TAKE, len(keys), *keys, *[str(q) for _, q in wanted])  # type: ignore[misc]
    except Exception as exc:  # Redis down or slow: Postgres alone decides, as before the gate
        logger.warning("fast gate skipped: %s", type(exc).__name__)
        return GateResult(GateState.SKIPPED)
    status = int(reply[0])
    if status == 1:
        return GateResult(GateState.PASSED, taken=dict(wanted))
    if status == 0:
        left = {t: max(int(v), 0) for (t, _), v in zip(wanted, reply[1:], strict=True)}
        return GateResult(GateState.SOLD_OUT, left=left)
    return GateResult(GateState.SKIPPED)


async def give_back(quantities: Mapping[uuid.UUID, int]) -> None:
    """Return seats to the counters that exist. Never raises: a lost give-back only makes a
    counter too low until the next resync."""
    wanted = _wanted(quantities)
    if not wanted or not get_settings().redis_gate_enabled:
        return
    keys = [key(t) for t, _ in wanted]
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            await _client().eval(_GIVE_BACK, len(keys), *keys, *[str(q) for _, q in wanted])  # type: ignore[misc]
    except Exception as exc:
        logger.warning("fast gate give-back lost (resync will fix it): %s", type(exc).__name__)


async def resync(db: AsyncSession, *, now: datetime) -> int:
    """Set every counter of tiers still on sale to Postgres's number (quantity minus
    reserved), with a fresh TTL. Returns how many counters were written."""
    if not get_settings().redis_gate_enabled:
        return 0
    counts = await inventory.gate_counts(db, now)
    await db.commit()  # end the read transaction before talking to Redis
    if not counts:
        return 0
    async with _client().pipeline(transaction=False) as pipe:
        for tier_id, left in counts.items():
            pipe.set(key(tier_id), left, ex=TTL_SECONDS)
        await pipe.execute()
    return len(counts)


inventory.on_seats_released(give_back)
