"""Password hashing (argon2id, D-022) and session tokens (D-020)."""

import asyncio
import functools
import hashlib
import secrets

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

# argon2id with pwdlib's default (OWASP-recommended) cost parameters.
_hasher = PasswordHash((Argon2Hasher(),))

# Each argon2 hash takes 64 MB of memory and real CPU time, so at most 2 run at once: on
# the free Render plan (512 MB, 0.1 CPU) ten logins at the same moment would otherwise need
# 640 MB (Milestone 14, D-085). The others wait their turn; nothing else is slowed down.
HASH_SLOTS = 2
_slots = asyncio.Semaphore(HASH_SLOTS)


@functools.cache
def _dummy_hash() -> str:
    """Verified against when the email is unknown, so "no such user" takes as long as
    "wrong password" and response times don't reveal which emails have accounts. Made on
    first use, not at import: at 0.1 CPU one hash takes seconds, and startup must be quick."""
    return _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> tuple[bool, str | None]:
    """Return (matches, new_hash). new_hash is set when the stored hash should be upgraded."""
    if password_hash is None:
        _hasher.verify(password, _dummy_hash())
        return False, None
    return _hasher.verify_and_update(password, password_hash)


async def hash_password_async(password: str) -> str:
    # argon2 deliberately burns CPU (~50ms on a full core); keep it off the event loop.
    async with _slots:
        return await asyncio.to_thread(hash_password, password)


async def verify_password_async(
    password: str, password_hash: str | None
) -> tuple[bool, str | None]:
    async with _slots:
        return await asyncio.to_thread(verify_password, password, password_hash)


def new_session_token() -> str:
    """A random 256-bit token, URL-safe. Only its hash is ever stored."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
