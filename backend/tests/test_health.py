"""Health endpoint tests. They need the docker Postgres and Redis (`make up`)."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import health as health_module
from app.main import app


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_health_ok_against_real_services(client: AsyncClient) -> None:
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "db": "ok", "redis": "ok"}


async def test_health_503_when_db_down(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def failing() -> str:
        return "error"

    monkeypatch.setattr(health_module, "check_db", failing)
    resp = await client.get("/api/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "error", "db": "error", "redis": "ok"}


async def test_health_503_when_redis_down(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def failing() -> str:
        return "error"

    monkeypatch.setattr(health_module, "check_redis", failing)
    resp = await client.get("/api/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "error", "db": "ok", "redis": "error"}
