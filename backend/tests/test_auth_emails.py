"""Email verification and password reset (Milestone 7, D-024, D-051).

The links come from the queued notification, exactly as the email would carry them; only the
SHA-256 hash of each token is stored.
"""

import hashlib
import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.modules.identity.models import AuthToken, User
from app.modules.notify.models import Notification, NotificationKind
from tests.conftest import PASSWORD, ClientFactory

NEW_PASSWORD = "a brand new passphrase"
RESET_PATH = "/api/auth/password-reset"


async def links(kind: NotificationKind, email: str) -> list[str]:
    async with SessionLocal() as db:
        user_id = await db.scalar(select(User.id).where(User.email == email))
        rows = (
            await db.scalars(
                select(Notification)
                .where(Notification.kind == kind, Notification.user_id == user_id)
                .order_by(Notification.created_at)
            )
        ).all()
    return [str(r.payload["link"]) for r in rows if r.payload]


def token_of(link: str) -> str:
    (token,) = parse_qs(urlparse(link).query)["token"]
    return token


async def email_of(client: AsyncClient) -> str:
    return str((await client.get("/api/auth/me")).json()["email"])


async def expire_tokens(email: str) -> None:
    async with SessionLocal() as db:
        user_id = await db.scalar(select(User.id).where(User.email == email))
        await db.execute(
            update(AuthToken)
            .where(AuthToken.user_id == user_id)
            .values(expires_at=AuthToken.created_at - timedelta(seconds=1))
        )
        await db.commit()


# --- Email verification -------------------------------------------------------------------


async def test_sign_up_queues_a_verify_link_that_works_once(
    make_client: ClientFactory, deliveries: list[uuid.UUID]
) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    assert (await buyer.get("/api/auth/me")).json()["email_verified"] is False
    (link,) = await links(NotificationKind.VERIFY_EMAIL, email)
    assert link.startswith("http://localhost:5180/verify-email?token=")
    assert len(deliveries) == 1  # sent right after the sign-up commits

    token = token_of(link)
    async with SessionLocal() as db:  # only the hash is stored
        stored = (await db.scalars(select(AuthToken.token_hash))).all()
    assert hashlib.sha256(token.encode()).hexdigest() in stored
    assert token not in stored

    anon = await make_client("anon")
    resp = await anon.post("/api/auth/verify-email", json={"token": token})
    assert resp.status_code == 200, resp.text
    assert (await buyer.get("/api/auth/me")).json()["email_verified"] is True

    again = await anon.post("/api/auth/verify-email", json={"token": token})
    assert again.status_code == 400
    assert "expired or was already used" in again.json()["detail"]


async def test_a_verify_link_expires_after_24_hours(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    (link,) = await links(NotificationKind.VERIFY_EMAIL, email)
    async with SessionLocal() as db:
        lifetime = await db.scalar(select(AuthToken.expires_at - AuthToken.created_at))
    assert lifetime == timedelta(hours=24)

    await expire_tokens(email)
    resp = await buyer.post("/api/auth/verify-email", json={"token": token_of(link)})
    assert resp.status_code == 400
    assert (await buyer.get("/api/auth/me")).json()["email_verified"] is False


async def test_unknown_or_reset_tokens_do_not_verify(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    resp = await buyer.post("/api/auth/verify-email", json={"token": "x" * 43})
    assert resp.status_code == 400
    await buyer.post(RESET_PATH, json={"email": await email_of(buyer)})
    (reset,) = await links(NotificationKind.PASSWORD_RESET, await email_of(buyer))
    wrong = await buyer.post("/api/auth/verify-email", json={"token": token_of(reset)})
    assert wrong.status_code == 400


async def test_resend_verification_is_for_logged_in_unverified_users_and_rate_limited(
    make_client: ClientFactory,
) -> None:
    anon = await make_client("anon")
    assert (await anon.post("/api/auth/verify-email/resend")).status_code == 401

    buyer = await make_client("buyer")
    email = await email_of(buyer)
    for _ in range(3):
        assert (await buyer.post("/api/auth/verify-email/resend")).status_code == 202
    limited = await buyer.post("/api/auth/verify-email/resend")
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers
    all_links = await links(NotificationKind.VERIFY_EMAIL, email)
    assert len(all_links) == 4  # sign-up plus three resends

    # Any of the still-valid links verifies; after that, resending is refused.
    ok = await buyer.post("/api/auth/verify-email", json={"token": token_of(all_links[-1])})
    assert ok.status_code == 200
    assert (await buyer.post("/api/auth/verify-email/resend")).status_code == 409


# --- Password reset -----------------------------------------------------------------------


async def test_forgot_password_answers_the_same_for_unknown_emails(
    make_client: ClientFactory,
) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    anon = await make_client("anon")

    known = await anon.post(RESET_PATH, json={"email": email.upper()})
    unknown = await anon.post(RESET_PATH, json={"email": "nobody-here@example.com"})

    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert "If an account exists" in known.json()["message"]
    assert len(await links(NotificationKind.PASSWORD_RESET, email)) == 1
    async with SessionLocal() as db:
        kinds = (await db.scalars(select(Notification.kind))).all()
    assert list(kinds).count(NotificationKind.PASSWORD_RESET) == 1


async def test_reset_sets_the_password_once_and_logs_out_every_session(
    make_client: ClientFactory,
) -> None:
    phone = await make_client("buyer")
    email = await email_of(phone)
    laptop = await make_client("anon")
    assert (
        await laptop.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    ).status_code == 200

    anon = await make_client("anon")
    await anon.post(RESET_PATH, json={"email": email})
    (link,) = await links(NotificationKind.PASSWORD_RESET, email)
    assert link.startswith("http://localhost:5180/reset-password?token=")
    token = token_of(link)

    resp = await anon.post(f"{RESET_PATH}/confirm", json={"token": token, "password": NEW_PASSWORD})
    assert resp.status_code == 200, resp.text

    assert (await phone.get("/api/auth/me")).status_code == 401
    assert (await laptop.get("/api/auth/me")).status_code == 401
    old = await anon.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert old.status_code == 401
    new = await anon.post("/api/auth/login", json={"email": email, "password": NEW_PASSWORD})
    assert new.status_code == 200
    assert new.json()["email_verified"] is True  # the link proved the address

    reused = await anon.post(
        f"{RESET_PATH}/confirm", json={"token": token, "password": "yet another password"}
    )
    assert reused.status_code == 400


async def test_resetting_while_logged_in_keeps_only_this_session(
    make_client: ClientFactory,
) -> None:
    here = await make_client("buyer")
    email = await email_of(here)
    elsewhere = await make_client("anon")
    await elsewhere.post("/api/auth/login", json={"email": email, "password": PASSWORD})

    await here.post(RESET_PATH, json={"email": email})
    (link,) = await links(NotificationKind.PASSWORD_RESET, email)
    resp = await here.post(
        f"{RESET_PATH}/confirm", json={"token": token_of(link), "password": NEW_PASSWORD}
    )
    assert resp.status_code == 200
    assert (await here.get("/api/auth/me")).status_code == 200
    assert (await elsewhere.get("/api/auth/me")).status_code == 401


async def test_a_reset_link_expires_after_an_hour(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    await buyer.post(RESET_PATH, json={"email": email})
    async with SessionLocal() as db:
        lifetime = await db.scalar(
            select(AuthToken.expires_at - AuthToken.created_at).where(
                AuthToken.purpose == "password_reset"
            )
        )
    assert lifetime == timedelta(hours=1)
    (link,) = await links(NotificationKind.PASSWORD_RESET, email)
    await expire_tokens(email)
    resp = await buyer.post(
        f"{RESET_PATH}/confirm", json={"token": token_of(link), "password": NEW_PASSWORD}
    )
    assert resp.status_code == 400
    assert "expired or was already used" in resp.json()["detail"]


async def test_a_used_reset_link_retires_the_others(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    await buyer.post(RESET_PATH, json={"email": email})
    await buyer.post(RESET_PATH, json={"email": email})
    first, second = await links(NotificationKind.PASSWORD_RESET, email)
    anon = await make_client("anon")
    ok = await anon.post(
        f"{RESET_PATH}/confirm", json={"token": token_of(second), "password": NEW_PASSWORD}
    )
    assert ok.status_code == 200
    stale = await anon.post(
        f"{RESET_PATH}/confirm", json={"token": token_of(first), "password": "another one here"}
    )
    assert stale.status_code == 400


async def test_reset_checks_the_new_password(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    await buyer.post(RESET_PATH, json={"email": email})
    (link,) = await links(NotificationKind.PASSWORD_RESET, email)
    short = await buyer.post(
        f"{RESET_PATH}/confirm", json={"token": token_of(link), "password": "short"}
    )
    assert short.status_code == 422
    # The link still works after a rejected password.
    ok = await buyer.post(
        f"{RESET_PATH}/confirm", json={"token": token_of(link), "password": NEW_PASSWORD}
    )
    assert ok.status_code == 200


async def test_forgot_password_is_rate_limited_per_email_and_per_ip(
    make_client: ClientFactory,
) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    anon = await make_client("anon")

    answers = [(await anon.post(RESET_PATH, json={"email": email})) for _ in range(5)]
    # Per email: the answer never changes (that would tell who has an account), but only
    # the first 3 in an hour send a link.
    assert {a.status_code for a in answers} == {202}
    assert len({a.text for a in answers}) == 1
    assert len(await links(NotificationKind.PASSWORD_RESET, email)) == 3

    # Per IP: 10 requests an hour in all, then 429 for anyone from that network.
    for i in range(5):
        r = await anon.post(RESET_PATH, json={"email": f"someone{i}@example.com"})
        assert r.status_code == 202
    limited = await anon.post(RESET_PATH, json={"email": "one-more@example.com"})
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers


async def test_google_only_accounts_get_no_verify_email(make_client: ClientFactory) -> None:
    """Sign-up with a password is what sends the verify link; nothing else does."""
    async with SessionLocal() as db:
        db.add(User(email="g-only@example.com", name="G", email_verified_at=None))
        await db.commit()
    assert await links(NotificationKind.VERIFY_EMAIL, "g-only@example.com") == []
