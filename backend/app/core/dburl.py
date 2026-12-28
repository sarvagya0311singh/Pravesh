"""DATABASE_URL as copied from Neon (or any Postgres), made safe for asyncpg (Milestone 14,
D-085).

Neon's console gives `postgresql://user:pass@ep-xxx.ap-southeast-1.aws.neon.tech/neondb?
sslmode=require&channel_binding=require`. asyncpg doesn't understand libpq's `sslmode` and
`channel_binding` options, so they are taken out of the URL and turned into a real TLS setup:

- any sslmode other than `disable` (require, verify-ca, verify-full, prefer, allow) means TLS
  WITH certificate and hostname checks, against the system's trusted CAs. That is stricter
  than libpq's `require`, which encrypts without checking who answers. Neon's certificates
  are publicly trusted, so nothing else is needed.
- no sslmode, or `disable`: plain TCP. Only for local development, the tests and the own
  server's internal Docker network.
- `channel_binding` is dropped: asyncpg doesn't do channel binding. The checked certificate
  already proves who the server is.
- Neon's pooled address (`-pooler` in the host, PgBouncer in transaction mode) gets
  asyncpg's statement cache turned off and unique statement names, so prepared statements
  from different server connections can't collide. Pravesh is meant to use the direct
  address (DEPLOY.md), but a pasted pooled one still works.

The URL holds the password: it is never logged or put into an error message.
"""

import ssl
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

DRIVER = "postgresql+asyncpg"
ACCEPTED_SCHEMES = frozenset({"postgres", "postgresql", "postgresql+asyncpg"})
# libpq options asyncpg doesn't take; handled here instead.
LIBPQ_ONLY = ("sslmode", "channel_binding")


class DatabaseUrlError(ValueError):
    """DATABASE_URL can't be used. The message never contains the URL."""


@dataclass(frozen=True)
class DatabaseTarget:
    url: URL = field(repr=False)  # holds the password
    connect_args: dict[str, Any] = field(repr=False)
    tls: bool
    pooled: bool


def _unique_statement_name() -> str:
    return f"__asyncpg_{uuid.uuid4().hex}__"


def tls_context() -> ssl.SSLContext:
    """TLS with certificate and hostname checks (the defaults of create_default_context)."""
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def parse_database_url(raw: str) -> DatabaseTarget:
    try:
        url = make_url(raw.strip())
    except ArgumentError:
        raise DatabaseUrlError(
            "DATABASE_URL isn't a valid database address (expected postgresql://...)."
        ) from None
    if url.drivername not in ACCEPTED_SCHEMES:
        raise DatabaseUrlError(
            f"DATABASE_URL must start with postgresql:// (it starts with {url.drivername}://)."
        )
    sslmode = str(url.query.get("sslmode", "")).lower()
    url = url.set(drivername=DRIVER).difference_update_query(LIBPQ_ONLY)

    connect_args: dict[str, Any] = {}
    tls = sslmode not in ("", "disable")
    if tls:
        connect_args["ssl"] = tls_context()
    pooled = "-pooler." in (url.host or "")
    if pooled:
        connect_args["statement_cache_size"] = 0
        connect_args["prepared_statement_name_func"] = _unique_statement_name
    return DatabaseTarget(url=url, connect_args=connect_args, tls=tls, pooled=pooled)
