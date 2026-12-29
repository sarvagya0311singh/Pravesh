"""Health endpoint tests. They need the docker Postgres and Redis (`make up`)."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.api import health as health_module
from app.main import app
from tests.conftest import ClientFactory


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


@pytest.fixture
def production(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "app_env", "production")


def client_from(ip: str, **headers: str) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app, client=(ip, 41000)),
        base_url="http://test",
        headers=headers,
    )


@pytest.mark.usefixtures("production")
async def test_production_health_is_only_a_status_for_the_public() -> None:
    async with client_from("203.0.113.9") as public:
        resp = await public.get("/api/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.usefixtures("production")
async def test_production_health_hides_which_part_is_down(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing() -> str:
        return "error"

    monkeypatch.setattr(health_module, "check_redis", failing)
    async with client_from("203.0.113.9") as public:
        resp = await public.get("/api/health")
    assert resp.status_code == 503
    assert resp.json() == {"status": "error"}


@pytest.mark.usefixtures("production")
async def test_production_health_details_for_local_requests_only() -> None:
    async with client_from("127.0.0.1") as local:
        assert (await local.get("/api/health")).json() == {
            "status": "ok",
            "db": "ok",
            "redis": "ok",
        }
    # Through the proxy (X-Forwarded-For present) it is never local, whatever it claims.
    async with client_from("127.0.0.1", **{"X-Forwarded-For": "127.0.0.1"}) as forwarded:
        assert (await forwarded.get("/api/health")).json() == {"status": "ok"}


async def test_production_health_details_for_admins(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    admin = await make_client("admin")
    buyer = await make_client("buyer")
    monkeypatch.setattr(get_settings(), "app_env", "production")
    for who, detailed in ((admin, True), (buyer, False)):
        token = who.cookies.get("pravesh_session")
        assert token
        async with client_from("203.0.113.9", Cookie=f"pravesh_session={token}") as public:
            body = (await public.get("/api/health")).json()
        assert ("db" in body) is detailed


async def test_live_answers_without_the_database_or_redis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Render's health check path (D-085): only says the process is up."""
    from app.api import health as health_module
    from app.main import app

    async def broken() -> str:
        raise AssertionError("must not be called")

    monkeypatch.setattr(health_module, "check_db", broken)
    monkeypatch.setattr(health_module, "check_redis", broken)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        resp = await c.get("/api/live")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
