"""DATABASE_URL as copied from Neon, and a pool that survives Neon sleeping (Milestone 14,
D-085)."""

import asyncio
import ssl

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from app.core.config import Settings
from app.core.db import make_engine
from app.core.dburl import DatabaseUrlError, parse_database_url
from tests.conftest import TEST_DATABASE_URL

SECRET = "npg_S3cretPassw0rd"
NEON_DIRECT = (
    f"postgresql://neondb_owner:{SECRET}@ep-cool-river-a1b2c3d4.ap-southeast-1.aws.neon.tech"
    "/neondb?sslmode=require&channel_binding=require"
)
NEON_POOLED = NEON_DIRECT.replace("-a1b2c3d4.", "-a1b2c3d4-pooler.")


def test_a_copied_neon_url_becomes_asyncpg_with_checked_tls() -> None:
    target = parse_database_url(NEON_DIRECT)
    assert target.url.drivername == "postgresql+asyncpg"
    assert target.url.host == "ep-cool-river-a1b2c3d4.ap-southeast-1.aws.neon.tech"
    assert target.url.password == SECRET
    assert target.url.database == "neondb"
    assert dict(target.url.query) == {}  # sslmode and channel_binding are handled here
    context = target.connect_args["ssl"]
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert target.tls and not target.pooled
    assert "statement_cache_size" not in target.connect_args


def test_the_pooled_address_turns_off_statement_caching() -> None:
    target = parse_database_url(NEON_POOLED)
    assert target.pooled
    assert target.connect_args["statement_cache_size"] == 0
    name = target.connect_args["prepared_statement_name_func"]
    assert name() != name()


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+asyncpg"])
def test_every_postgres_scheme_is_accepted(scheme: str) -> None:
    raw = NEON_DIRECT.replace("postgresql://", f"{scheme}://")
    assert parse_database_url(raw).url.drivername == "postgresql+asyncpg"


@pytest.mark.parametrize("mode", ["require", "verify-ca", "verify-full", "prefer", "REQUIRE"])
def test_every_sslmode_but_disable_means_checked_tls(mode: str) -> None:
    target = parse_database_url(f"postgresql://u:p@db.example.com/app?sslmode={mode}")
    assert target.connect_args["ssl"].verify_mode == ssl.CERT_REQUIRED


@pytest.mark.parametrize(
    "raw",
    [
        "postgresql+asyncpg://pravesh:pravesh@localhost:5432/pravesh",
        "postgresql://pravesh:pravesh@postgres:5432/pravesh?sslmode=disable",
    ],
)
def test_local_and_internal_databases_use_plain_tcp(raw: str) -> None:
    target = parse_database_url(raw)
    assert not target.tls and "ssl" not in target.connect_args


@pytest.mark.parametrize("raw", [f"mysql://root:{SECRET}@db/app", f"not a url {SECRET}"])
def test_a_wrong_url_is_refused_without_showing_it(raw: str) -> None:
    with pytest.raises(DatabaseUrlError) as caught:
        parse_database_url(raw)
    assert SECRET not in str(caught.value)


def test_the_parsed_url_never_shows_the_password() -> None:
    target = parse_database_url(NEON_DIRECT)
    assert SECRET not in repr(target)
    assert SECRET not in str(target.url)  # SQLAlchemy masks it as ***


def test_a_settings_error_never_echoes_the_database_url() -> None:
    with pytest.raises(ValidationError) as caught:
        Settings(
            app_env="production",
            database_url=f"postgresql://u:{SECRET}x@ep-x.aws.neon.tech/neondb?sslmode=require",
        )
    assert SECRET not in str(caught.value)


# --- Against a real database ---------------------------------------------------------


def _as_copied(url: str) -> str:
    """The test database's address written the way Neon's console writes it."""
    plain = make_url(url).set(drivername="postgresql")
    rendered = plain.render_as_string(hide_password=False)
    return rendered + "?sslmode=disable&channel_binding=disable"


async def test_transactions_and_advisory_locks_work_through_the_converted_url() -> None:
    engine = make_engine(_as_copied(TEST_DATABASE_URL), pool_size=2, max_overflow=0)
    order: list[str] = []
    try:
        first_has_it = asyncio.Event()

        async def first() -> None:
            async with engine.begin() as conn:
                await conn.execute(text("SELECT pg_advisory_xact_lock(424242)"))
                order.append("first in")
                first_has_it.set()
                await asyncio.sleep(0.5)
                order.append("first out")

        async def second() -> None:
            await first_has_it.wait()
            async with engine.begin() as conn:
                await conn.execute(text("SELECT pg_advisory_xact_lock(424242)"))
                order.append("second in")
                order.append("second out")

        await asyncio.gather(first(), second())
        # The second transaction waited for the first one's lock to be released.
        assert order == ["first in", "first out", "second in", "second out"]

        async with engine.connect() as conn:
            await conn.execute(text("CREATE TEMP TABLE t (n int)"))
            await conn.commit()
            async with conn.begin():
                await conn.execute(text("INSERT INTO t VALUES (1)"))
            trans = await conn.begin()
            await conn.execute(text("INSERT INTO t VALUES (2)"))
            await trans.rollback()
            assert (await conn.execute(text("SELECT array_agg(n) FROM t"))).scalar() == [1]
    finally:
        await engine.dispose()


async def test_the_pool_survives_the_database_closing_its_connections() -> None:
    """Neon closes every connection when it scales to zero. The next request must get a
    fresh connection instead of an error."""
    engine = make_engine(
        _as_copied(TEST_DATABASE_URL), pool_pre_ping=True, pool_size=2, max_overflow=0
    )
    try:
        async with engine.connect() as conn:
            pid = (await conn.execute(text("SELECT pg_backend_pid()"))).scalar()
        # The pooled connection is now idle; the server drops it (as a sleeping Neon does).
        killer = make_engine(_as_copied(TEST_DATABASE_URL), poolclass=NullPool)
        async with killer.connect() as conn:
            await conn.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
        await killer.dispose()

        async with engine.connect() as conn:
            new_pid = (await conn.execute(text("SELECT pg_backend_pid()"))).scalar()
        assert new_pid != pid
    finally:
        await engine.dispose()
