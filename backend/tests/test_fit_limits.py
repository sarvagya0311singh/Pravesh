"""Limits that keep the app inside Render's free plan (512 MB, 0.1 CPU; Milestone 14, D-085)."""

import asyncio
import importlib
import time
from typing import Any

import pytest

from app.modules.events import images
from app.modules.events import service as events_service
from app.modules.identity import security


async def _max_running(monkeypatch: pytest.MonkeyPatch, module: Any, name: str, calls: Any) -> int:
    running = peak = 0

    def slow(*args: Any, **kwargs: Any) -> Any:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        time.sleep(0.05)
        running -= 1
        return "done"

    monkeypatch.setattr(module, name, slow)
    await asyncio.gather(*calls())
    return peak


async def test_at_most_two_password_hashes_run_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    peak = await _max_running(
        monkeypatch,
        security,
        "verify_password",
        lambda: [security.verify_password_async("pw", None) for _ in range(8)],
    )
    assert peak == security.HASH_SLOTS == 2


async def test_one_cover_is_processed_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    async def one() -> None:
        async with events_service._image_slot:
            await asyncio.to_thread(images.process_cover, b"")

    peak = await _max_running(
        monkeypatch, images, "process_cover", lambda: [one() for _ in range(4)]
    )
    assert peak == 1


def test_importing_the_app_does_not_hash_a_password(monkeypatch: pytest.MonkeyPatch) -> None:
    """At 0.1 CPU one argon2 hash takes seconds; startup must not pay for it."""
    from pwdlib import PasswordHash

    calls: list[str] = []
    real = PasswordHash.hash

    def counting(self: PasswordHash, password: str | bytes, **kwargs: Any) -> str:
        calls.append("hash")
        return real(self, password, **kwargs)

    monkeypatch.setattr(PasswordHash, "hash", counting)
    importlib.reload(security)
    assert calls == []
    security._dummy_hash()  # made on first use
    assert calls == ["hash"]
