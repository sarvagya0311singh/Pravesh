"""Identity tests: passwords, sessions, roles, rate limiting, CSRF and Google sign-in."""

import hashlib
from collections.abc import AsyncIterator, Iterator
from datetime import timedelta
from typing import Annotated, Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.main import app
from app.modules.identity import Role, google, require_role, service
from app.modules.identity.dependencies import SESSION_COOKIE
from app.modules.identity.models import OAuthAccount, Session, User
from app.modules.identity.security import hash_password, verify_password
from tests.conftest import ORIGIN

PASSWORD = "correct horse battery"


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers={"Origin": ORIGIN}
    ) as c:
        yield c


async def register(
    client: AsyncClient, email: str = "asha@example.com", password: str = PASSWORD
) -> dict[str, Any]:
    resp = await client.post(
        "/api/auth/register", json={"name": "Asha", "email": email, "password": password}
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


# --- Passwords ---------------------------------------------------------------------------


def test_password_hash_is_argon2id_and_verifies() -> None:
    hashed = hash_password(PASSWORD)
    assert hashed.startswith("$argon2id$")
    assert PASSWORD not in hashed
    assert verify_password(PASSWORD, hashed)[0] is True
    assert verify_password("wrong password", hashed)[0] is False
    assert verify_password(PASSWORD, None)[0] is False  # Google-only account


# --- Register, login, logout -------------------------------------------------------------


async def test_register_me_logout_me(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/auth/register",
        json={"name": "Asha", "email": "Asha@Example.COM", "password": PASSWORD},
    )
    assert resp.status_code == 201
    user = resp.json()
    assert user["email"] == "asha@example.com"  # stored lower-cased (D-019)
    assert user["role"] == "buyer"
    assert user["has_password"] is True
    assert user["email_verified"] is False

    set_cookie = resp.headers["set-cookie"].lower()
    assert f"{SESSION_COOKIE}=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "path=/" in set_cookie

    # Only the SHA-256 hash of the token is stored.
    token = client.cookies[SESSION_COOKIE]
    async with SessionLocal() as db:
        stored = await db.scalar(select(Session.token_hash))
    assert stored == hashlib.sha256(token.encode()).hexdigest()
    assert stored != token

    me = await client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]

    assert (await client.post("/api/auth/logout")).status_code == 204
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Session)) == 0

    # Even replaying the old cookie no longer works.
    client.cookies.set(SESSION_COOKIE, token)
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_login_sets_session(client: AsyncClient) -> None:
    await register(client)
    client.cookies.clear()
    resp = await client.post(
        "/api/auth/login", json={"email": "ASHA@example.com", "password": PASSWORD}
    )
    assert resp.status_code == 200
    assert (await client.get("/api/auth/me")).json()["email"] == "asha@example.com"


async def test_wrong_password_and_unknown_email_get_the_same_generic_error(
    client: AsyncClient,
) -> None:
    await register(client)
    client.cookies.clear()
    wrong = await client.post(
        "/api/auth/login", json={"email": "asha@example.com", "password": "not it at all"}
    )
    unknown = await client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "not it at all"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Wrong email or password."}
    assert SESSION_COOKIE not in wrong.headers.get("set-cookie", "")


async def test_duplicate_email_is_rejected(client: AsyncClient) -> None:
    await register(client)
    client.cookies.clear()
    resp = await client.post(
        "/api/auth/register",
        json={"name": "Someone else", "email": "ASHA@example.com", "password": "another pass"},
    )
    assert resp.status_code == 409
    assert resp.json() == {"detail": "An account with this email already exists. Log in instead."}
    assert SESSION_COOKIE not in resp.headers.get("set-cookie", "")
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 1


@pytest.mark.parametrize("password", ["short", "x" * 129])
async def test_register_enforces_password_length(client: AsyncClient, password: str) -> None:
    resp = await client.post(
        "/api/auth/register", json={"name": "Asha", "email": "a@example.com", "password": password}
    )
    assert resp.status_code == 422


# --- Sessions ----------------------------------------------------------------------------


async def test_expired_session_is_rejected(client: AsyncClient) -> None:
    await register(client)
    async with SessionLocal() as db:
        await db.execute(update(Session).values(expires_at=func.now() - timedelta(seconds=1)))
        await db.commit()
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_inactive_user_session_is_rejected(client: AsyncClient) -> None:
    await register(client)
    async with SessionLocal() as db:
        await db.execute(update(User).values(is_active=False))
        await db.commit()
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_missing_or_made_up_cookie_is_401(client: AsyncClient) -> None:
    assert (await client.get("/api/auth/me")).status_code == 401
    client.cookies.set(SESSION_COOKIE, "made-up-token")
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_last_seen_is_touched_at_most_hourly(client: AsyncClient) -> None:
    await register(client)

    async def set_last_seen(ago: timedelta) -> None:
        async with SessionLocal() as db:
            await db.execute(update(Session).values(last_seen_at=func.now() - ago))
            await db.commit()

    async def age() -> timedelta:
        async with SessionLocal() as db:
            seen = await db.scalar(select(Session.last_seen_at))
        assert seen is not None
        delta: timedelta = service.utcnow() - seen
        return delta

    await set_last_seen(timedelta(minutes=10))
    await client.get("/api/auth/me")
    assert await age() > timedelta(minutes=9)  # not touched

    await set_last_seen(timedelta(hours=2))
    await client.get("/api/auth/me")
    assert await age() < timedelta(minutes=1)  # touched


async def test_cleanup_deletes_only_expired_sessions(client: AsyncClient) -> None:
    await register(client, "one@example.com")
    await register(client, "two@example.com")
    async with SessionLocal() as db:
        first = await db.scalar(select(Session.id).order_by(Session.created_at).limit(1))
        await db.execute(
            update(Session)
            .where(Session.id == first)
            .values(expires_at=func.now() - timedelta(days=1))
        )
        await db.commit()
        assert await service.delete_expired_sessions(db) == 1
        assert await db.scalar(select(func.count()).select_from(Session)) == 1


# --- Roles -------------------------------------------------------------------------------

guarded = FastAPI()


@guarded.get("/organiser-only")
async def organiser_only(
    user: Annotated[User, Depends(require_role(Role.ORGANISER, Role.ADMIN))],
) -> dict[str, str]:
    return {"hello": user.name}


async def test_role_guard_returns_403_then_allows_after_switching(client: AsyncClient) -> None:
    await register(client)
    async with AsyncClient(transport=ASGITransport(app=guarded), base_url="http://test") as g:
        assert (await g.get("/organiser-only")).status_code == 401
        g.cookies.set(SESSION_COOKIE, client.cookies[SESSION_COOKIE])
        denied = await g.get("/organiser-only")
        assert denied.status_code == 403
        assert denied.json() == {"detail": "You don't have access to this."}

        resp = await client.post("/api/me/organiser", json={"organiser_name": "Asha Live"})
        assert resp.status_code == 200
        assert (await g.get("/organiser-only")).status_code == 200


async def test_become_organiser(client: AsyncClient) -> None:
    await register(client)
    resp = await client.post("/api/me/organiser", json={"organiser_name": "  Asha Live  "})
    assert resp.status_code == 200
    assert resp.json()["role"] == "organiser"
    assert resp.json()["organiser_name"] == "Asha Live"
    me = (await client.get("/api/auth/me")).json()
    assert me["role"] == "organiser"

    assert (
        await client.post("/api/me/organiser", json={"organiser_name": "   "})
    ).status_code == 422
    client.cookies.clear()
    assert (await client.post("/api/me/organiser", json={"organiser_name": "X"})).status_code == 401


async def test_admin_keeps_role_when_setting_organiser_name(client: AsyncClient) -> None:
    await register(client)
    async with SessionLocal() as db:
        _, created = await service.create_or_promote_admin(
            db, email="asha@example.com", name=None, password=None
        )
    assert created is False
    resp = await client.post("/api/me/organiser", json={"organiser_name": "Asha Live"})
    assert resp.json()["role"] == "admin"


async def test_create_admin_creates_new_account() -> None:
    async with SessionLocal() as db:
        user, created = await service.create_or_promote_admin(
            db, email="Boss@Example.com", name="Boss", password=PASSWORD
        )
    assert created is True
    assert user.role == Role.ADMIN
    assert user.email == "boss@example.com"


# --- Rate limiting (D-022) ---------------------------------------------------------------


async def test_login_rate_limit_kicks_in_on_sixth_failure(client: AsyncClient) -> None:
    await register(client)
    client.cookies.clear()
    bad = {"email": "asha@example.com", "password": "wrong password"}
    for _ in range(5):
        assert (await client.post("/api/auth/login", json=bad)).status_code == 401

    sixth = await client.post("/api/auth/login", json=bad)
    assert sixth.status_code == 429
    assert sixth.json()["detail"] == "Too many failed attempts. Try again in 15 minutes."
    assert int(sixth.headers["retry-after"]) > 0

    # Locked out even with the right password until the window ends.
    good = {"email": "asha@example.com", "password": PASSWORD}
    assert (await client.post("/api/auth/login", json=good)).status_code == 429


async def test_successful_login_resets_failure_count(client: AsyncClient) -> None:
    await register(client)
    client.cookies.clear()
    bad = {"email": "asha@example.com", "password": "wrong password"}
    good = {"email": "asha@example.com", "password": PASSWORD}
    for _ in range(4):
        await client.post("/api/auth/login", json=bad)
    assert (await client.post("/api/auth/login", json=good)).status_code == 200
    for _ in range(5):
        assert (await client.post("/api/auth/login", json=bad)).status_code == 401


async def test_login_is_also_limited_per_email_from_any_ip(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-070: 20 failures for one email in an hour, from many networks, lock that email."""
    from app.modules.identity import router as identity_router

    await register(client)
    client.cookies.clear()
    ips = iter(f"203.0.113.{n}" for n in range(1, 100))
    monkeypatch.setattr(identity_router, "_client_ip", lambda request: next(ips))
    bad = {"email": "asha@example.com", "password": "wrong password"}
    for _ in range(20):  # 20 networks, one guess each: the per-IP limit never triggers
        assert (await client.post("/api/auth/login", json=bad)).status_code == 401

    blocked = await client.post("/api/auth/login", json=bad)
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == (
        "Too many failed attempts for this account. Try again in 60 minutes."
    )
    good = {"email": "asha@example.com", "password": PASSWORD}
    assert (await client.post("/api/auth/login", json=good)).status_code == 429
    other = {"email": "someone@example.com", "password": "wrong password"}
    assert (await client.post("/api/auth/login", json=other)).status_code == 401


async def test_register_is_rate_limited_per_ip(client: AsyncClient) -> None:
    for i in range(10):
        await register(client, f"user{i}@example.com")
    resp = await client.post(
        "/api/auth/register",
        json={"name": "One more", "email": "more@example.com", "password": PASSWORD},
    )
    assert resp.status_code == 429


# --- CSRF Origin check (D-020) -----------------------------------------------------------


async def test_non_get_with_foreign_or_missing_origin_is_rejected(client: AsyncClient) -> None:
    body = {"name": "Asha", "email": "asha@example.com", "password": PASSWORD}
    foreign = await client.post(
        "/api/auth/register", json=body, headers={"Origin": "https://evil.example"}
    )
    assert foreign.status_code == 403

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as bare:
        missing = await bare.post("/api/auth/register", json=body)
        assert missing.status_code == 403
        # Safe methods don't need an Origin.
        assert (await bare.get("/api/auth/providers")).status_code == 200

    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(User)) == 0


# --- Google sign-in (D-023) --------------------------------------------------------------

DISCOVERY = {
    "authorization_endpoint": "https://accounts.example/auth",
    "token_endpoint": "https://accounts.example/token",
    "jwks_uri": "https://accounts.example/certs",
}


@pytest.fixture
def google_on(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "google_client_id", "test-client-id")
    monkeypatch.setattr(settings, "google_client_secret", "test-secret")

    async def discovery() -> dict[str, Any]:
        return DISCOVERY

    monkeypatch.setattr(google, "_discovery", discovery)


async def test_providers_reports_google_status(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (await client.get("/api/auth/providers")).json() == {"google": False}
    assert (await client.get("/api/auth/google/login")).status_code == 404
    monkeypatch.setattr(get_settings(), "google_client_id", "id")
    monkeypatch.setattr(get_settings(), "google_client_secret", "secret")
    assert (await client.get("/api/auth/providers")).json() == {"google": True}


async def start_google(client: AsyncClient) -> dict[str, str]:
    resp = await client.get("/api/auth/google/login")
    assert resp.status_code == 302
    query = {k: v[0] for k, v in parse_qs(urlsplit(resp.headers["location"]).query).items()}
    assert query["code_challenge_method"] == "S256"
    assert query["client_id"] == "test-client-id"
    assert client.cookies[google.STATE_COOKIE] == query["state"]
    return query


def mock_exchange(
    monkeypatch: pytest.MonkeyPatch, identity: service.GoogleIdentity, expect_nonce: str
) -> None:
    async def exchange(code: str, *, verifier: str, nonce: str) -> service.GoogleIdentity:
        assert code == "auth-code"
        assert nonce == expect_nonce  # the nonce stored at login is the one checked
        assert len(verifier) >= 43
        return identity

    monkeypatch.setattr(google, "exchange_code", exchange)


@pytest.mark.usefixtures("google_on")
async def test_google_callback_with_bad_state_is_rejected(client: AsyncClient) -> None:
    query = await start_google(client)
    resp = await client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": "forged"}
    )
    assert resp.status_code == 302
    assert resp.headers["location"].endswith("/login?error=google&reason=bad_state")
    assert SESSION_COOKIE not in resp.headers.get("set-cookie", "")

    # Login CSRF: an attacker's genuine state, but this browser's cookie holds its own state.
    attacker = await start_google(client)
    victim = await start_google(client)
    resp = await client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": attacker["state"]}
    )
    assert resp.headers["location"].endswith("reason=bad_state")
    assert client.cookies.get(google.STATE_COOKIE) in (None, victim["state"])

    # A real state without any state cookie is rejected too.
    client.cookies.clear()
    resp = await client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": query["state"]}
    )
    assert resp.headers["location"].endswith("reason=bad_state")


@pytest.mark.usefixtures("google_on")
async def test_google_callback_creates_a_new_user(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    query = await start_google(client)
    mock_exchange(
        monkeypatch,
        service.GoogleIdentity(sub="g-1", email="Ravi@Gmail.com", email_verified=True, name="Ravi"),
        query["nonce"],
    )
    resp = await client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": query["state"]}
    )
    assert resp.status_code == 302
    assert resp.headers["location"] == get_settings().frontend_url + "/account"

    me = (await client.get("/api/auth/me")).json()
    assert me["email"] == "ravi@gmail.com"
    assert me["has_password"] is False
    assert me["email_verified"] is True
    assert me["role"] == "buyer"

    # The state is single use.
    client.cookies.set(google.STATE_COOKIE, query["state"])
    replay = await client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": query["state"]}
    )
    assert replay.headers["location"].endswith("reason=bad_state")


@pytest.mark.usefixtures("google_on")
async def test_google_links_existing_user_only_when_email_verified(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    existing = await register(client, "asha@example.com")
    client.cookies.clear()

    # Unverified Google email: no link, no session.
    query = await start_google(client)
    mock_exchange(
        monkeypatch,
        service.GoogleIdentity(
            sub="g-2", email="asha@example.com", email_verified=False, name="Asha"
        ),
        query["nonce"],
    )
    resp = await client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": query["state"]}
    )
    assert resp.headers["location"].endswith("reason=unverified_email")
    assert (await client.get("/api/auth/me")).status_code == 401

    # Verified: linked to the same user.
    query = await start_google(client)
    mock_exchange(
        monkeypatch,
        service.GoogleIdentity(
            sub="g-2", email="asha@example.com", email_verified=True, name="Asha"
        ),
        query["nonce"],
    )
    resp = await client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": query["state"]}
    )
    me = (await client.get("/api/auth/me")).json()
    assert me["id"] == existing["id"]
    assert me["has_password"] is True
    assert me["email_verified"] is True

    async with SessionLocal() as db:
        links = (await db.scalars(select(OAuthAccount))).all()
    assert [(a.provider, a.provider_account_id, str(a.user_id)) for a in links] == [
        ("google", "g-2", existing["id"])
    ]

    # Next time Google is recognised by its account id, even if the email changed there.
    client.cookies.clear()
    query = await start_google(client)
    mock_exchange(
        monkeypatch,
        service.GoogleIdentity(
            sub="g-2", email="asha.new@example.com", email_verified=True, name="Asha"
        ),
        query["nonce"],
    )
    await client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": query["state"]}
    )
    assert (await client.get("/api/auth/me")).json()["id"] == existing["id"]


# --- Google ID token verification (real joserfc checks, mocked network) ------------------


@pytest.fixture
def google_network(google_on: None) -> Iterator[dict[str, Any]]:
    """Serve a token endpoint and JWKS signed with a throwaway RSA key."""
    import time

    import httpx
    from joserfc import jwt
    from joserfc.jwk import RSAKey

    key = RSAKey.generate_key(2048, parameters={"kid": "test-key", "use": "sig"})
    claims: dict[str, Any] = {
        "iss": "https://accounts.google.com",
        "aud": "test-client-id",
        "sub": "g-9",
        "email": "meera@example.com",
        "email_verified": True,
        "name": "Meera",
        "nonce": "expected-nonce",
        "iat": int(time.time()),
        "exp": int(time.time()) + 600,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/certs":
            return httpx.Response(200, json={"keys": [key.as_dict(private=False)]})
        form = parse_qs(request.content.decode())
        assert form["code_verifier"] == ["the-verifier"]
        assert form["client_secret"] == ["test-secret"]
        id_token = jwt.encode({"alg": "RS256", "kid": "test-key"}, claims, key)
        return httpx.Response(200, json={"access_token": "x", "id_token": id_token})

    google.transport = httpx.MockTransport(handler)
    google._cache.clear()
    yield claims
    google.transport = None
    google._cache.clear()


async def test_exchange_code_verifies_id_token(google_network: dict[str, Any]) -> None:
    identity = await google.exchange_code(
        "auth-code", verifier="the-verifier", nonce="expected-nonce"
    )
    assert identity == service.GoogleIdentity(
        sub="g-9", email="meera@example.com", email_verified=True, name="Meera"
    )


@pytest.mark.parametrize(
    ("claim", "value"),
    [("nonce", "other-nonce"), ("aud", "someone-else"), ("iss", "https://evil.example")],
)
async def test_exchange_code_rejects_bad_claims(
    google_network: dict[str, Any], claim: str, value: str
) -> None:
    google_network[claim] = value
    with pytest.raises(service.GoogleSignInError):
        await google.exchange_code("auth-code", verifier="the-verifier", nonce="expected-nonce")


async def test_exchange_code_rejects_expired_token(google_network: dict[str, Any]) -> None:
    google_network["exp"] = google_network["iat"] - 3600
    with pytest.raises(service.GoogleSignInError):
        await google.exchange_code("auth-code", verifier="the-verifier", nonce="expected-nonce")
