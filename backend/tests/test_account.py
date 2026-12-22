"""Account settings (Milestone 11): editing the name and organiser name, and changing the
password (current password needed, rate limited, other sessions logged out)."""

from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update

from app.core.db import SessionLocal
from app.modules.identity.models import Session, User
from tests.conftest import ORIGIN, PASSWORD, ClientFactory

NEW_PASSWORD = "a brand new passphrase"
CHANGE = "/api/me/password"


async def email_of(client: AsyncClient) -> str:
    return str((await client.get("/api/auth/me")).json()["email"])


async def second_login(email: str, password: str = PASSWORD) -> AsyncClient:
    """The same account logged in on another device."""
    from app.main import app

    other = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers={"Origin": ORIGIN}
    )
    resp = await other.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return other


async def session_count(email: str) -> int:
    async with SessionLocal() as db:
        return int(
            await db.scalar(
                select(func.count())
                .select_from(Session)
                .join(User, Session.user_id == User.id)
                .where(User.email == email)
            )
            or 0
        )


# --- Profile ------------------------------------------------------------------------------


async def test_anyone_can_change_their_name(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    resp = await buyer.patch("/api/me", json={"name": "  Asha Rao  "})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Asha Rao"
    assert (await buyer.get("/api/auth/me")).json()["name"] == "Asha Rao"


async def test_a_blank_name_is_refused(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    resp = await buyer.patch("/api/me", json={"name": "   "})
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][-1] == "name"


async def test_organisers_and_admins_can_change_the_organiser_name(
    make_client: ClientFactory,
) -> None:
    for role in ("organiser", "admin"):
        client = await make_client(role)
        if role == "admin":
            await client.post("/api/me/organiser", json={"organiser_name": "Admin Co"})
        resp = await client.patch("/api/me", json={"organiser_name": "Bright Lights"})
        assert resp.status_code == 200, resp.text
        assert resp.json()["organiser_name"] == "Bright Lights"


async def test_a_buyer_cannot_set_an_organiser_name_here(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    resp = await buyer.patch("/api/me", json={"organiser_name": "Sneaky Co"})
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][-1] == "organiser_name"
    me = (await buyer.get("/api/auth/me")).json()
    assert me["organiser_name"] is None and me["role"] == "buyer"


async def test_the_email_address_cannot_be_changed(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    before = await email_of(buyer)
    resp = await buyer.patch("/api/me", json={"email": "new@example.com"})
    assert resp.status_code == 422
    assert await email_of(buyer) == before


async def test_profile_changes_need_a_login(make_client: ClientFactory) -> None:
    anon = await make_client("anon")
    assert (await anon.patch("/api/me", json={"name": "X"})).status_code == 401
    body = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    assert (await anon.post(CHANGE, json=body)).status_code == 401


# --- Password change ----------------------------------------------------------------------


async def test_changing_the_password_keeps_this_session_and_ends_the_others(
    make_client: ClientFactory,
) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    phone = await second_login(email)
    try:
        assert await session_count(email) == 2
        resp = await buyer.post(
            CHANGE, json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}
        )
        assert resp.status_code == 200, resp.text

        assert (await buyer.get("/api/auth/me")).status_code == 200  # this one stays
        assert (await phone.get("/api/auth/me")).status_code == 401  # the other is gone
        assert await session_count(email) == 1
    finally:
        await phone.aclose()

    anon = await make_client("anon")
    old = await anon.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert old.status_code == 401
    new = await anon.post("/api/auth/login", json={"email": email, "password": NEW_PASSWORD})
    assert new.status_code == 200


async def test_a_wrong_current_password_changes_nothing(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    resp = await buyer.post(
        CHANGE, json={"current_password": "not my password", "new_password": NEW_PASSWORD}
    )
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][-1] == "current_password"

    anon = await make_client("anon")
    still = await anon.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert still.status_code == 200


async def test_the_new_password_follows_the_sign_up_rules(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    for bad in ("short", "x" * 129):
        resp = await buyer.post(CHANGE, json={"current_password": PASSWORD, "new_password": bad})
        assert resp.status_code == 422
        assert resp.json()["detail"][0]["loc"][-1] == "new_password"


async def test_password_changes_are_rate_limited_per_user(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    wrong = {"current_password": "guess number x", "new_password": NEW_PASSWORD}
    for _ in range(5):
        assert (await buyer.post(CHANGE, json=wrong)).status_code == 422
    blocked = await buyer.post(
        CHANGE, json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers

    other = await make_client("buyer")  # someone else isn't affected
    ok = await other.post(CHANGE, json={"current_password": PASSWORD, "new_password": NEW_PASSWORD})
    assert ok.status_code == 200


async def test_a_google_only_account_has_no_password_to_change(
    make_client: ClientFactory,
) -> None:
    buyer = await make_client("buyer")
    email = await email_of(buyer)
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.email == email).values(password_hash=None))
        await db.commit()

    me = (await buyer.get("/api/auth/me")).json()
    assert me["has_password"] is False
    resp = await buyer.post(
        CHANGE, json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    )
    assert resp.status_code == 409
    assert "Set a password" in resp.json()["detail"]

    # "Set a password" uses the existing reset-email flow.
    sent = await buyer.post("/api/auth/password-reset", json={"email": email})
    assert sent.status_code == 202
