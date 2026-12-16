"""Signed QR tokens (D-049).

A token is `PV1.` + base64url (no padding) of:

    version (1 byte) | key id (1 byte) | ticket id (16) | event id (16) | Ed25519 signature (64)

The signature covers the first 34 bytes. Ed25519 means a scanner needs only the public key
(GET /api/tickets/public-keys) to tell a real ticket from a forged one, even offline. The
token holds no personal data, and it only proves authenticity: whether the ticket may enter
(not used, not void, this event) always comes from the database.

`make ticket-key` (app/modules/tickets/cli.py) prints a new key.
"""

import base64
import binascii
import logging
import os
import uuid
from dataclasses import dataclass
from functools import cache

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.core.config import get_settings

logger = logging.getLogger(__name__)

PREFIX = "PV1."
VERSION = 1
SIGNED_LENGTH = 1 + 1 + 16 + 16
TOKEN_LENGTH = SIGNED_LENGTH + 64


class InvalidToken(Exception):
    """Not a genuine Pravesh ticket token (or not for the expected event)."""


@dataclass(frozen=True)
class Claims:
    ticket_id: uuid.UUID
    event_id: uuid.UUID
    key_id: int


def _b64decode(value: str) -> bytes:
    """base64 or base64url, with or without padding."""
    cleaned = value.strip().replace("+", "-").replace("/", "_").rstrip("=")
    return base64.urlsafe_b64decode(cleaned + "=" * (-len(cleaned) % 4))


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _private_from_text(value: str, where: str) -> Ed25519PrivateKey:
    try:
        raw = _b64decode(value)
    except binascii.Error, ValueError:
        raw = b""
    if len(raw) != 32:
        raise RuntimeError(f"{where} isn't a valid ticket signing key (run `make ticket-key`).")
    return Ed25519PrivateKey.from_private_bytes(raw)


def _development_key() -> Ed25519PrivateKey:
    """Read the local key file, creating it (owner-only) on first use."""
    path = get_settings().ticket_key_file
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return _private_from_text(path.read_text(encoding="utf-8"), str(path))
    raw = Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(base64.urlsafe_b64encode(raw).decode() + "\n")
    logger.warning(
        "TICKET_SIGNING_KEY is not set: generated a development ticket signing key in %s "
        "(git-ignored). Set TICKET_SIGNING_KEY (make ticket-key) outside development.",
        path,
    )
    return Ed25519PrivateKey.from_private_bytes(raw)


@cache
def _signing_key() -> tuple[int, Ed25519PrivateKey]:
    settings = get_settings()
    if settings.ticket_signing_key:
        return settings.ticket_key_id, _private_from_text(
            settings.ticket_signing_key, "TICKET_SIGNING_KEY"
        )
    if not settings.is_development:
        raise RuntimeError("TICKET_SIGNING_KEY must be set outside development (make ticket-key).")
    return settings.ticket_key_id, _development_key()


def reset_keys() -> None:
    """Forget the loaded key (tests, after changing settings)."""
    _signing_key.cache_clear()


def _verifying_keys() -> dict[int, Ed25519PublicKey]:
    """Public keys by key id. One key today; rotating would add the previous one here."""
    key_id, private = _signing_key()
    return {key_id: private.public_key()}


def sign_token(ticket_id: uuid.UUID, event_id: uuid.UUID) -> str:
    key_id, private = _signing_key()
    signed = bytes([VERSION, key_id]) + ticket_id.bytes + event_id.bytes
    return PREFIX + _b64encode(signed + private.sign(signed))


def read_token(text: str, *, expected_event_id: uuid.UUID | None = None) -> Claims:
    """Check a token's signature (and, if given, its event). Raises InvalidToken."""
    if not text.startswith(PREFIX):
        raise InvalidToken("Not a Pravesh ticket.")
    body = text.removeprefix(PREFIX)
    try:
        raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except binascii.Error, ValueError:
        raise InvalidToken("Not a Pravesh ticket.") from None
    if len(raw) != TOKEN_LENGTH or raw[0] != VERSION or _b64encode(raw) != body:
        raise InvalidToken("Not a Pravesh ticket.")
    public = _verifying_keys().get(raw[1])
    if public is None:
        raise InvalidToken("Signed with an unknown key.")
    try:
        public.verify(raw[SIGNED_LENGTH:], raw[:SIGNED_LENGTH])
    except InvalidSignature:
        raise InvalidToken("The signature doesn't match.") from None
    claims = Claims(
        ticket_id=uuid.UUID(bytes=raw[2:18]), event_id=uuid.UUID(bytes=raw[18:34]), key_id=raw[1]
    )
    if expected_event_id is not None and claims.event_id != expected_event_id:
        raise InvalidToken("This ticket is for a different event.")
    return claims


def public_keys() -> list[dict[str, object]]:
    return [
        {
            "key_id": key_id,
            "algorithm": "Ed25519",
            "public_key": _b64encode(
                public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            ),
        }
        for key_id, public in sorted(_verifying_keys().items())
    ]


def new_key_lines(key_id: int = 1) -> list[str]:
    raw = Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    return [
        f"TICKET_SIGNING_KEY={base64.urlsafe_b64encode(raw).decode()}",
        f"TICKET_KEY_ID={key_id}",
    ]
