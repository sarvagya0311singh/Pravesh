"""Organiser events API: ownership, validation, publishing, time zones, covers, tiers, promos."""

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.modules.events.models import Event
from tests.conftest import ClientFactory

BASE = "/api/organiser/events"


def local(days: int = 30, hour: int = 20, minute: int = 0) -> str:
    """A local date-time string `days` from now, e.g. '2027-01-14T20:00'."""
    d = datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=days)
    return f"{d.isoformat()}T{hour:02d}:{minute:02d}"


def event_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "title": "Stand-up Night",
        "category": "comedy",
        "description": "Line one\nLine two",
        "venue_name": "The Chuckle Cellar",
        "venue_address": "Pun Street",
        "city": "Mumbai",
        "starts_at_local": local(hour=20),
        "ends_at_local": local(hour=22),
        "capacity": 200,
    }
    return {**body, **overrides}


async def create_event(client: AsyncClient, **overrides: Any) -> dict[str, Any]:
    resp = await client.post(BASE, json=event_body(**overrides))
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()
    return data


async def add_tier(
    client: AsyncClient, event_id: str, *, expect: int = 201, **overrides: Any
) -> dict[str, Any]:
    body = {"name": "General", "price_paise": 49900, "quantity": 100, **overrides}
    resp = await client.post(f"{BASE}/{event_id}/tiers", json=body)
    assert resp.status_code == expect, resp.text
    data: dict[str, Any] = resp.json()
    return data


def field_error(resp_json: dict[str, Any]) -> tuple[str, str]:
    issue = resp_json["detail"][0]
    return issue["loc"][-1], issue["msg"]


# --- Ownership (D-028) -------------------------------------------------------------------


async def test_ownership_404_for_other_organisers_403_for_buyers_admin_reads(
    make_client: ClientFactory,
) -> None:
    owner = await make_client("organiser")
    other = await make_client("organiser")
    buyer = await make_client("buyer")
    admin = await make_client("admin")
    event = await create_event(owner)
    url = f"{BASE}/{event['id']}"

    # Another organiser can't tell the event exists.
    assert (await other.get(url)).status_code == 404
    assert (await other.patch(url, json={"title": "Mine now"})).status_code == 404
    assert (await other.delete(url)).status_code == 404
    assert (
        await other.post(f"{url}/tiers", json={"name": "X", "price_paise": 100, "quantity": 1})
    ).status_code == 404
    assert (await other.get(BASE)).json() == []

    # Buyers are turned away by role.
    assert (await buyer.get(BASE)).status_code == 403
    assert (await buyer.get(url)).status_code == 403

    # Admins can read anything but only change their own events.
    assert (await admin.get(url)).status_code == 200
    assert (await admin.patch(url, json={"title": "Admin edit"})).status_code == 403
    assert (await admin.get(BASE)).json() == []
    assert [e["id"] for e in (await admin.get(BASE, params={"all": "true"})).json()] == [
        event["id"]
    ]

    assert (await owner.get(url)).json()["title"] == "Stand-up Night"


async def test_list_shows_tier_count_and_total_quantity(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    await add_tier(owner, event["id"], quantity=60)
    await add_tier(owner, event["id"], name="VIP", quantity=40, price_paise=199900)
    [row] = (await owner.get(BASE)).json()
    assert row["tier_count"] == 2
    assert row["total_quantity"] == 100
    assert row["status"] == "draft"


# --- Validation (D-026, D-027) -----------------------------------------------------------


async def test_event_must_end_after_it_starts(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    resp = await owner.post(BASE, json=event_body(ends_at_local=local(hour=19)))
    assert resp.status_code == 422
    assert field_error(resp.json())[0] == "ends_at_local"

    event = await create_event(owner)
    resp = await owner.patch(f"{BASE}/{event['id']}", json={"ends_at_local": local(hour=19)})
    assert resp.status_code == 422
    assert field_error(resp.json()) == ("ends_at_local", "The event must end after it starts.")


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"title": "ab"}, "title"),
        ({"capacity": 0}, "capacity"),
        ({"capacity": 100_001}, "capacity"),
        ({"category": "opera"}, "category"),
        ({"timezone": "Mars/Olympus"}, "timezone"),
        ({"description": "x" * 5001}, "description"),
    ],
)
async def test_event_field_validation(
    make_client: ClientFactory, overrides: dict[str, Any], field: str
) -> None:
    owner = await make_client("organiser")
    resp = await owner.post(BASE, json=event_body(**overrides))
    assert resp.status_code == 422
    assert field_error(resp.json())[0] == field


async def test_tier_sale_window_must_end_before_the_event_starts(
    make_client: ClientFactory,
) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)  # starts at 20:00 local
    resp = await owner.post(
        f"{BASE}/{event['id']}/tiers",
        json={
            "name": "General",
            "price_paise": 49900,
            "quantity": 10,
            "sale_ends_at_local": local(hour=21),
        },
    )
    assert resp.status_code == 422
    assert field_error(resp.json()) == (
        "sale_ends_at_local",
        "The sale must end by the time the event starts.",
    )

    tier = await add_tier(
        owner, event["id"], sale_starts_at_local=local(days=1), sale_ends_at_local=local(hour=20)
    )
    assert tier["tiers"][0]["sale_ends_at_local"].startswith(local(hour=20))

    # Moving the event earlier than a tier's sale end is refused too.
    resp = await owner.patch(f"{BASE}/{event['id']}", json={"starts_at_local": local(hour=18)})
    assert resp.status_code == 422
    assert field_error(resp.json())[0] == "starts_at_local"


async def test_tier_quantities_must_fit_capacity(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner, capacity=100)
    await add_tier(owner, event["id"], quantity=70)
    data = await add_tier(owner, event["id"], name="VIP", quantity=30)  # exactly fills it
    vip = data["tiers"][1]

    resp = await owner.post(
        f"{BASE}/{event['id']}/tiers", json={"name": "Extra", "price_paise": 100, "quantity": 1}
    )
    assert resp.status_code == 422
    field, msg = field_error(resp.json())
    assert field == "quantity"
    assert "capacity of 100" in msg and "0 tickets left" in msg

    resp = await owner.patch(f"{BASE}/{event['id']}/tiers/{vip['id']}", json={"quantity": 31})
    assert resp.status_code == 422

    resp = await owner.patch(f"{BASE}/{event['id']}", json={"capacity": 99})
    assert resp.status_code == 422
    assert field_error(resp.json())[0] == "capacity"

    resp = await owner.patch(f"{BASE}/{event['id']}", json={"capacity": 150})
    assert resp.status_code == 200
    await add_tier(owner, event["id"], name="Extra", quantity=50)


@pytest.mark.parametrize("price", [0, 99, -100])
async def test_tier_price_must_be_at_least_one_rupee(
    make_client: ClientFactory, price: int
) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    resp = await owner.post(
        f"{BASE}/{event['id']}/tiers", json={"name": "Cheap", "price_paise": price, "quantity": 1}
    )
    assert resp.status_code == 422
    assert field_error(resp.json())[0] == "price_paise"
    await add_tier(owner, event["id"], price_paise=100)  # ₹1 is fine


@pytest.mark.parametrize(
    ("kind", "value"), [("percent", 0), ("percent", 101), ("flat", 99), ("flat", 0)]
)
async def test_promo_value_ranges(make_client: ClientFactory, kind: str, value: int) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    resp = await owner.post(
        f"{BASE}/{event['id']}/promo-codes", json={"code": "SAVE", "kind": kind, "value": value}
    )
    assert resp.status_code == 422
    assert field_error(resp.json())[0] == "value"


async def test_promo_code_is_upper_cased_and_unique_per_event(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    other_event = await create_event(owner, title="Another Night")
    url = f"{BASE}/{event['id']}/promo-codes"

    data = (
        await owner.post(url, json={"code": " early-bird ", "kind": "percent", "value": 20})
    ).json()
    assert data["promo_codes"][0]["code"] == "EARLY-BIRD"

    dup = await owner.post(url, json={"code": "Early-Bird", "kind": "flat", "value": 5000})
    assert dup.status_code == 422
    assert field_error(dup.json()) == ("code", "This event already has the code EARLY-BIRD.")

    bad = await owner.post(url, json={"code": "no spaces!", "kind": "flat", "value": 5000})
    assert bad.status_code == 422
    assert field_error(bad.json())[0] == "code"

    # The same code on a different event is fine.
    resp = await owner.post(
        f"{BASE}/{other_event['id']}/promo-codes",
        json={"code": "EARLY-BIRD", "kind": "percent", "value": 10},
    )
    assert resp.status_code == 201


async def test_promo_update_and_deactivate(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    url = f"{BASE}/{event['id']}/promo-codes"
    data = (await owner.post(url, json={"code": "SAVE10", "kind": "percent", "value": 10})).json()
    promo_id = data["promo_codes"][0]["id"]

    # Switching to flat with a percentage-sized value is caught against the stored kind.
    resp = await owner.patch(f"{url}/{promo_id}", json={"kind": "flat"})
    assert resp.status_code == 422
    assert field_error(resp.json())[0] == "value"

    resp = await owner.patch(
        f"{url}/{promo_id}", json={"kind": "flat", "value": 15000, "max_uses": 50}
    )
    promo = resp.json()["promo_codes"][0]
    assert (promo["kind"], promo["value"], promo["max_uses"]) == ("flat", 15000, 50)

    resp = await owner.post(f"{url}/{promo_id}/deactivate")
    assert resp.json()["promo_codes"][0]["is_active"] is False


# --- Publishing (D-028) ------------------------------------------------------------------


async def test_publish_needs_a_tier(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    resp = await owner.post(f"{BASE}/{event['id']}/publish")
    assert resp.status_code == 422
    assert "add at least one ticket tier" in resp.json()["detail"]


async def test_publish_needs_a_future_start_and_a_venue(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(
        owner, starts_at_local=local(days=-2), ends_at_local=local(days=-2, hour=23), venue_name=""
    )
    await add_tier(owner, event["id"])  # with a tier, the other problems are what's left
    resp = await owner.post(f"{BASE}/{event['id']}/publish")
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert "set a start time in the future" in detail
    assert "add the venue name" in detail


async def test_publish_succeeds_and_fixes_the_slug(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner, title="Diljit Live: Mumbai!")
    assert event["slug"].startswith("diljit-live-mumbai-")

    # While it's a draft, the slug follows the title.
    renamed = (await owner.patch(f"{BASE}/{event['id']}", json={"title": "Diljit Live"})).json()
    assert renamed["slug"].startswith("diljit-live-") and renamed["slug"] != event["slug"]

    await add_tier(owner, event["id"])
    published = (await owner.post(f"{BASE}/{event['id']}/publish")).json()
    assert published["status"] == "published"
    assert published["published_at"] is not None

    # After publishing, editing the title never changes the slug.
    edited = (await owner.patch(f"{BASE}/{event['id']}", json={"title": "Diljit, Encore"})).json()
    assert edited["title"] == "Diljit, Encore"
    assert edited["slug"] == published["slug"] == renamed["slug"]

    assert (await owner.post(f"{BASE}/{event['id']}/publish")).status_code == 409


async def test_deleting_published_event_is_refused_but_drafts_can_go(
    make_client: ClientFactory,
) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    await add_tier(owner, event["id"])
    await owner.post(f"{BASE}/{event['id']}/publish")
    resp = await owner.delete(f"{BASE}/{event['id']}")
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Only drafts can be deleted. Cancel the event instead."

    draft = await create_event(owner, title="Draft Night")
    assert (await owner.delete(f"{BASE}/{draft['id']}")).status_code == 204
    assert (await owner.get(f"{BASE}/{draft['id']}")).status_code == 404


async def test_cancel_rules(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    url = f"{BASE}/{event['id']}"
    assert (await owner.post(f"{url}/cancel")).status_code == 409  # drafts are deleted instead

    await add_tier(owner, event["id"])
    await owner.post(f"{url}/publish")
    cancelled = (await owner.post(f"{url}/cancel")).json()
    assert cancelled["status"] == "cancelled"
    assert cancelled["cancelled_at"] is not None

    assert (await owner.patch(url, json={"title": "Back on"})).status_code == 409
    assert (await owner.delete(url)).status_code == 409


async def test_published_event_keeps_at_least_one_tier(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    data = await add_tier(owner, event["id"])
    await owner.post(f"{BASE}/{event['id']}/publish")
    tier_id = data["tiers"][0]["id"]
    assert (await owner.delete(f"{BASE}/{event['id']}/tiers/{tier_id}")).status_code == 409


async def test_reorder_tiers(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    await add_tier(owner, event["id"], name="A", quantity=10)
    await add_tier(owner, event["id"], name="B", quantity=10)
    data = await add_tier(owner, event["id"], name="C", quantity=10)
    ids = [t["id"] for t in data["tiers"]]

    resp = await owner.put(
        f"{BASE}/{event['id']}/tiers/order", json={"tier_ids": [ids[2], ids[0], ids[1]]}
    )
    assert [t["name"] for t in resp.json()["tiers"]] == ["C", "A", "B"]
    fetched = (await owner.get(f"{BASE}/{event['id']}")).json()
    assert [t["name"] for t in fetched["tiers"]] == ["C", "A", "B"]

    resp = await owner.put(f"{BASE}/{event['id']}/tiers/order", json={"tier_ids": ids[:2]})
    assert resp.status_code == 422


# --- Time zones (D-026) ------------------------------------------------------------------


async def test_local_time_round_trip(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(
        owner,
        starts_at_local="2027-12-20T20:00",
        ends_at_local="2027-12-20T23:00",
        timezone="Asia/Kolkata",
    )
    assert event["timezone"] == "Asia/Kolkata"
    assert event["starts_at"] == "2027-12-20T14:30:00Z"
    assert event["starts_at_local"] == "2027-12-20T20:00:00"

    async with SessionLocal() as db:
        stored = await db.scalar(select(Event.starts_at))
    assert stored == datetime(2027, 12, 20, 14, 30, tzinfo=UTC)

    # Changing only the time zone keeps the wall-clock time: 8:00 PM in London.
    moved = (await owner.patch(f"{BASE}/{event['id']}", json={"timezone": "Europe/London"})).json()
    assert moved["starts_at_local"] == "2027-12-20T20:00:00"
    assert moved["starts_at"] == "2027-12-20T20:00:00Z"


# --- Cover images (D-028b) ---------------------------------------------------------------


def jpeg_with_gps(width: int = 2000, height: int = 1000) -> bytes:
    img = Image.new("RGB", (width, height), (180, 120, 40))
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # Make
    exif[0x8825] = {1: "N", 2: (28.0, 36.0, 50.0)}  # GPSInfo
    out = io.BytesIO()
    img.save(out, format="JPEG", exif=exif)
    return out.getvalue()


def media_path(cover_url: str) -> Path:
    return get_settings().media_root / cover_url.removeprefix("/media/")


async def test_cover_upload_accepts_a_real_image_and_strips_metadata(
    make_client: ClientFactory,
) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    url = f"{BASE}/{event['id']}/cover"
    raw = jpeg_with_gps()
    assert b"SecretCam" in raw

    resp = await owner.post(url, files={"file": ("../../etc/passwd.jpg", raw, "image/jpeg")})
    assert resp.status_code == 200, resp.text
    cover_url = resp.json()["cover_url"]
    assert cover_url.startswith(f"/media/covers/{event['id']}/") and cover_url.endswith(".webp")
    assert "passwd" not in cover_url

    path = media_path(cover_url)
    stored = path.read_bytes()
    assert b"SecretCam" not in stored
    with Image.open(io.BytesIO(stored)) as img:
        assert img.format == "WEBP"
        assert img.width == 1600 and img.height == 800
        assert not img.getexif()

    # Served at /media/... for development.
    served = await owner.get(cover_url)
    assert served.status_code == 200
    assert served.content == stored

    # Replacing deletes the old file; removing clears it.
    png = io.BytesIO()
    Image.new("RGBA", (300, 200), (0, 0, 0, 0)).save(png, format="PNG")
    resp = await owner.post(url, files={"file": ("cover.png", png.getvalue(), "image/png")})
    new_url = resp.json()["cover_url"]
    assert new_url != cover_url and not path.exists()
    resp = await owner.delete(url)
    assert resp.json()["cover_url"] is None
    assert not media_path(new_url).exists()


async def test_cover_upload_rejects_a_fake_image(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    fake = b"<?php system($_GET['c']); ?>" + b"\x00" * 100
    resp = await owner.post(
        f"{BASE}/{event['id']}/cover", files={"file": ("photo.jpg", fake, "image/jpeg")}
    )
    assert resp.status_code == 422
    assert field_error(resp.json()) == ("file", "That file isn't a JPEG, PNG or WebP image.")

    gif = io.BytesIO()
    Image.new("RGB", (10, 10)).save(gif, format="GIF")
    resp = await owner.post(
        f"{BASE}/{event['id']}/cover", files={"file": ("photo.jpg", gif.getvalue(), "image/jpeg")}
    )
    assert resp.status_code == 422


async def test_cover_upload_rejects_files_over_5_mb(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    big = b"\xff\xd8\xff" + b"\x00" * (5 * 1024 * 1024)
    resp = await owner.post(
        f"{BASE}/{event['id']}/cover", files={"file": ("big.jpg", big, "image/jpeg")}
    )
    assert resp.status_code == 413
    assert resp.json()["detail"] == "That image is bigger than 5 MB. Choose a smaller file."
    assert (await owner.get(f"{BASE}/{event['id']}")).json()["cover_url"] is None


@pytest.mark.parametrize(
    ("fmt", "size", "limit"),
    [("JPEG", (6000, 4200), 25), ("PNG", (4000, 3100), 12), ("WEBP", (4000, 3100), 12)],
)
async def test_cover_upload_refuses_too_many_pixels(
    make_client: ClientFactory, fmt: str, size: tuple[int, int], limit: int
) -> None:
    """A small file can still unpack to a huge image; the limits keep memory inside the free
    plan's 512 MB (Milestone 14, D-085). Checked from the header, before decoding."""
    owner = await make_client("organiser")
    event = await create_event(owner)
    big = io.BytesIO()
    Image.new("RGB", size, (10, 10, 10)).save(big, format=fmt)  # just over, a tiny file
    resp = await owner.post(
        f"{BASE}/{event['id']}/cover", files={"file": ("big", big.getvalue(), "image/png")}
    )
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["msg"] == (
        f"That image is too large ({limit} megapixels at most). Choose a smaller one."
    )


async def test_a_24_megapixel_camera_photo_is_accepted(make_client: ClientFactory) -> None:
    owner = await make_client("organiser")
    event = await create_event(owner)
    ok = io.BytesIO()
    Image.new("RGB", (6000, 4000), (10, 10, 10)).save(ok, format="JPEG")  # 24 MP camera photo
    resp = await owner.post(
        f"{BASE}/{event['id']}/cover", files={"file": ("ok.jpg", ok.getvalue(), "image/jpeg")}
    )
    assert resp.status_code == 200, resp.text
