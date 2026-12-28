"""Covers stored in the database (STORAGE_BACKEND=database, Milestone 14, D-085)."""

import io
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from PIL import Image
from sqlalchemy import event, func, select

from app.api.media import KEY_PATTERN, etag_for
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.core.storage import DatabaseStorage, MediaFile, get_storage
from tests.conftest import ClientFactory
from tests.test_events import BASE, add_tier, create_event


def png(size: tuple[int, int] = (400, 200)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (200, 120, 40)).save(out, format="PNG")
    return out.getvalue()


@pytest.fixture
def db_media(monkeypatch: pytest.MonkeyPatch) -> None:
    """The app as it runs on Render: covers in Postgres. Must come before make_client."""
    import app.main as main

    monkeypatch.setattr(get_settings(), "storage_backend", "database")
    monkeypatch.setattr(main, "app", main.create_app())


async def stored_keys() -> list[str]:
    async with SessionLocal() as db:
        return list((await db.scalars(select(MediaFile.key).order_by(MediaFile.key))).all())


def key_of(cover_url: str) -> str:
    return cover_url.removeprefix("/media/")


async def test_the_configured_backend_is_used(db_media: None) -> None:
    assert isinstance(get_storage(), DatabaseStorage)


async def test_upload_serve_replace_and_remove_a_cover(
    db_media: None, make_client: ClientFactory
) -> None:
    owner = await make_client("organiser")
    ev = await create_event(owner)
    url = f"{BASE}/{ev['id']}/cover"

    resp = await owner.post(url, files={"file": ("../../x.png", png(), "image/png")})
    assert resp.status_code == 200, resp.text
    cover_url = resp.json()["cover_url"]
    assert cover_url.startswith(f"/media/covers/{ev['id']}/") and cover_url.endswith(".webp")
    assert await stored_keys() == [key_of(cover_url)]
    # Nothing was written to disk.
    assert not (get_settings().media_root / "covers" / ev["id"]).exists()

    served = await owner.get(cover_url)
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/webp"
    assert served.headers["x-content-type-options"] == "nosniff"
    assert served.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert served.headers["cdn-cache-control"] == "public, max-age=31536000, immutable"
    assert served.headers["etag"] == etag_for(key_of(cover_url))
    assert "set-cookie" not in served.headers
    with Image.open(io.BytesIO(served.content)) as img:
        assert img.format == "WEBP"

    # A browser revalidating gets a 304 with no body.
    again = await owner.get(cover_url, headers={"If-None-Match": served.headers["etag"]})
    assert again.status_code == 304 and again.content == b""
    head = await owner.head(cover_url)
    assert head.status_code == 200 and head.content == b""

    # Replacing removes the old row; removing the cover removes the last one.
    resp = await owner.post(url, files={"file": ("c.png", png((300, 300)), "image/png")})
    new_url = resp.json()["cover_url"]
    assert new_url != cover_url
    assert await stored_keys() == [key_of(new_url)]
    assert (await owner.get(cover_url)).status_code == 404
    resp = await owner.delete(url)
    assert resp.json()["cover_url"] is None
    assert await stored_keys() == []
    assert (await owner.get(new_url)).status_code == 404


async def test_deleting_a_draft_removes_its_cover(
    db_media: None, make_client: ClientFactory
) -> None:
    owner = await make_client("organiser")
    ev = await create_event(owner)
    await owner.post(f"{BASE}/{ev['id']}/cover", files={"file": ("c.png", png(), "image/png")})
    assert len(await stored_keys()) == 1
    assert (await owner.delete(f"{BASE}/{ev['id']}")).status_code == 204
    assert await stored_keys() == []


@pytest.mark.parametrize(
    "path",
    [
        f"/media/covers/{uuid.uuid4()}/{uuid.uuid4().hex}.webp",  # well formed, unknown
        "/media/%2e%2e/%2e%2e/etc/passwd",
        "/media/covers/..%2F..%2Fetc%2Fpasswd",
        f"/media/covers/{uuid.uuid4()}/../../etc/passwd.webp",
        f"/media/covers/{uuid.uuid4()}/x.webp/",
        f"/media/covers/{uuid.uuid4()}/x.png",
        f"/media/COVERS/{uuid.uuid4()}/x.webp",
        f"/media//covers/{uuid.uuid4()}/x.webp",
        "/media/covers/not-a-uuid/x.webp",
        "/media/",
        "/media/covers\\..\\x.webp",
    ],
)
async def test_unknown_keys_and_path_tricks_are_404(
    db_media: None, make_client: ClientFactory, path: str
) -> None:
    client = await make_client("anon")
    resp = await client.get(path)
    assert resp.status_code == 404
    assert "immutable" not in resp.headers.get("cache-control", "")


async def test_only_image_files_are_served(db_media: None, make_client: ClientFactory) -> None:
    """Even a row with another content type (never written by the app) isn't served."""
    key = f"covers/{uuid.uuid4()}/{uuid.uuid4().hex}.webp"
    await DatabaseStorage().save(key, b"<script>alert(1)</script>", "text/html")
    client = await make_client("anon")
    assert (await client.get(f"/media/{key}")).status_code == 404


def test_keys_the_app_creates_match_the_served_pattern() -> None:
    assert KEY_PATTERN.fullmatch(f"covers/{uuid.uuid4()}/{uuid.uuid4().hex}.webp")
    assert KEY_PATTERN.fullmatch(f"covers/{uuid.uuid4()}/demo.webp")  # seed and demo mode


@pytest.fixture
def statements() -> Iterator[list[str]]:
    """Every SQL statement the app sends while the fixture is active."""
    seen: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
        seen.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", record)
    yield seen
    event.remove(engine.sync_engine, "before_cursor_execute", record)


async def test_event_pages_and_lists_never_read_cover_bytes(
    db_media: None, make_client: ClientFactory, statements: list[str]
) -> None:
    owner = await make_client("organiser")
    ev = await create_event(owner)
    await add_tier(owner, ev["id"])
    await owner.post(f"{BASE}/{ev['id']}/cover", files={"file": ("c.png", png(), "image/png")})
    assert (await owner.post(f"{BASE}/{ev['id']}/publish")).status_code == 200
    anon = await make_client("anon")

    statements.clear()
    listing = await anon.get("/api/events")
    page = await anon.get(f"/api/events/{ev['slug']}")
    mine = await owner.get(BASE)
    edit = await owner.get(f"{BASE}/{ev['id']}")
    assert all(r.status_code == 200 for r in (listing, page, mine, edit))
    assert page.json()["cover_url"].startswith("/media/covers/")
    assert statements and not any("media_files" in s for s in statements)


async def test_saving_the_same_key_twice_keeps_one_row(db_media: None) -> None:
    storage = DatabaseStorage()
    key = f"covers/{uuid.uuid4()}/demo.webp"
    await storage.save(key, b"one", "image/webp")
    await storage.save(key, b"two", "image/webp")
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(MediaFile)) == 1
    assert await storage.load(key) == ("image/webp", b"two")


async def test_local_storage_still_serves_from_disk(make_client: ClientFactory) -> None:
    """Development is unchanged: files on disk, no database rows."""
    owner = await make_client("organiser")
    ev = await create_event(owner)
    resp = await owner.post(
        f"{BASE}/{ev['id']}/cover", files={"file": ("c.png", png(), "image/png")}
    )
    assert (await owner.get(resp.json()["cover_url"])).status_code == 200
    assert await stored_keys() == []
