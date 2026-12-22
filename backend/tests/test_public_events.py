"""Public catalogue (D-031) and demo seed (D-032)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.modules.events.models import Category, Event, EventStatus, TicketTier
from app.modules.events.public import SaleState, sale_state
from tests.conftest import ClientFactory

PUBLIC = "/api/events"
NOW = datetime.now(UTC)


async def me_id(client: AsyncClient) -> uuid.UUID:
    return uuid.UUID((await client.get("/api/auth/me")).json()["id"])


async def insert_event(
    organiser_id: uuid.UUID,
    *,
    title: str = "Stand-up Night",
    starts_in: timedelta = timedelta(days=10),
    hours: int = 2,
    status: EventStatus = EventStatus.PUBLISHED,
    city: str = "Mumbai",
    category: Category = Category.COMEDY,
    venue_name: str = "The Chuckle Cellar",
    timezone: str = "Asia/Kolkata",
    starts_at: datetime | None = None,
    tiers: list[dict[str, Any]] | None = None,
) -> Event:
    """Write an event straight to the database: the only way to get events in the past."""
    start = starts_at or NOW + starts_in
    event = Event(
        organiser_id=organiser_id,
        slug=f"e-{uuid.uuid4().hex[:12]}",
        title=title,
        category=category,
        venue_name=venue_name,
        city=city,
        timezone=timezone,
        starts_at=start,
        ends_at=start + timedelta(hours=hours),
        capacity=500,
        status=status,
        tiers=[
            TicketTier(
                sort_order=i, **{"name": "General", "price_paise": 49900, "quantity": 100, **t}
            )
            for i, t in enumerate(tiers if tiers is not None else [{}])
        ],
    )
    async with SessionLocal() as db:
        db.add(event)
        await db.commit()
        await db.refresh(event)
    return event


async def listed(client: AsyncClient, **params: str) -> list[str]:
    resp = await client.get(PUBLIC, params=params)
    assert resp.status_code == 200, resp.text
    return [item["title"] for item in resp.json()["items"]]


# --- Listing ------------------------------------------------------------------------------


async def test_listing_shows_only_published_events_that_have_not_ended(
    make_client: ClientFactory,
) -> None:
    org = await make_client("organiser")
    oid = await me_id(org)
    await insert_event(oid, title="Upcoming", starts_in=timedelta(days=3))
    await insert_event(oid, title="Happening now", starts_in=timedelta(hours=-1), hours=3)
    await insert_event(oid, title="Ended", starts_in=timedelta(days=-2))
    await insert_event(oid, title="Draft", status=EventStatus.DRAFT)
    await insert_event(oid, title="Cancelled", status=EventStatus.CANCELLED)
    await insert_event(oid, title="Later", starts_in=timedelta(days=20))

    anon = await make_client("anon")
    assert await listed(anon) == ["Happening now", "Upcoming", "Later"]  # soonest first


async def test_listing_filters_and_search(make_client: ClientFactory) -> None:
    org = await make_client("organiser")
    oid = await me_id(org)
    await insert_event(oid, title="Comedy in Mumbai", city="Mumbai")
    await insert_event(oid, title="Jazz in Pune", city="Pune", category=Category.CONCERT)
    await insert_event(
        oid,
        title="Fort concert",
        city="Jodhpur",
        category=Category.CONCERT,
        venue_name="Moonlit Ramparts Amphitheatre",
    )
    await insert_event(oid, title="100% Improv", city="mumbai", venue_name="Studio_9")
    anon = await make_client("anon")

    assert await listed(anon, city="MUMBAI") == ["Comedy in Mumbai", "100% Improv"]
    assert await listed(anon, category="concert") == ["Jazz in Pune", "Fort concert"]
    assert await listed(anon, city="pune", category="concert") == ["Jazz in Pune"]
    assert await listed(anon, q="fort") == ["Fort concert"]  # title
    assert await listed(anon, q="ramparts") == ["Fort concert"]  # venue
    assert await listed(anon, q="%") == ["100% Improv"]  # LIKE wildcards are literal
    assert await listed(anon, q="studi_") == []  # "_" is not a wildcard
    assert await listed(anon, q="studio_9") == ["100% Improv"]
    assert (await anon.get(PUBLIC, params={"category": "opera"})).status_code == 422


async def test_date_filters_use_the_events_own_calendar(make_client: ClientFactory) -> None:
    """00:30 IST on 10 Jan is 19:00 UTC on 9 Jan; it belongs to 10 Jan."""
    org = await make_client("organiser")
    oid = await me_id(org)
    year = NOW.year + 1
    await insert_event(
        oid, title="Just after midnight", starts_at=datetime(year, 1, 9, 19, 0, tzinfo=UTC)
    )
    await insert_event(oid, title="Evening", starts_at=datetime(year, 1, 11, 14, 30, tzinfo=UTC))
    anon = await make_client("anon")

    day = f"{year}-01-10"
    assert await listed(anon, **{"from": day, "to": day}) == ["Just after midnight"]
    assert await listed(anon, **{"from": f"{year}-01-11"}) == ["Evening"]
    assert await listed(anon, to=f"{year}-01-09") == []


async def test_pagination_is_stable(make_client: ClientFactory) -> None:
    org = await make_client("organiser")
    oid = await me_id(org)
    same_time = NOW + timedelta(days=5)
    # 25 events, 10 of them at the very same moment (the id breaks the tie).
    for i in range(15):
        await insert_event(oid, title=f"E{i:02d}", starts_in=timedelta(days=6, hours=i))
    for i in range(10):
        await insert_event(oid, title=f"Tie{i}", starts_at=same_time)
    anon = await make_client("anon")

    first = (await anon.get(PUBLIC)).json()
    assert len(first["items"]) == 20 and first["next_cursor"]
    # An event added between page loads, earlier than the cursor, doesn't shift page two.
    await insert_event(oid, title="Added later", starts_in=timedelta(days=1))
    second = (await anon.get(PUBLIC, params={"cursor": first["next_cursor"]})).json()
    assert second["next_cursor"] is None

    slugs = [e["slug"] for e in first["items"] + second["items"]]
    assert len(slugs) == 25 and len(set(slugs)) == 25
    titles = [e["title"] for e in first["items"] + second["items"]]
    assert set(titles[:10]) == {f"Tie{i}" for i in range(10)}
    assert titles[10:] == [f"E{i:02d}" for i in range(15)]

    bad = await anon.get(PUBLIC, params={"cursor": "not-a-cursor"})
    assert bad.status_code == 422
    assert "first page" in bad.json()["detail"]


async def test_filter_options_list_cities_and_categories_with_upcoming_events(
    make_client: ClientFactory,
) -> None:
    org = await make_client("organiser")
    oid = await me_id(org)
    await insert_event(oid, city="Mumbai")
    await insert_event(oid, city="mumbai", category=Category.CONCERT)
    await insert_event(oid, city="Pune", category=Category.WORKSHOP)
    await insert_event(oid, city="Goa", status=EventStatus.CANCELLED, category=Category.SPORTS)
    await insert_event(oid, city="Kochi", starts_in=timedelta(days=-3))
    anon = await make_client("anon")

    data = (await anon.get(f"{PUBLIC}/filters")).json()
    assert data["cities"][0].lower() == "mumbai" and len(data["cities"]) == 2
    assert data["cities"][1] == "Pune"
    assert data["categories"] == ["concert", "comedy", "workshop"]  # in the fixed order


async def test_cards_show_the_lowest_price_on_sale(make_client: ClientFactory) -> None:
    org = await make_client("organiser")
    oid = await me_id(org)
    later = NOW + timedelta(days=2)
    await insert_event(
        oid,
        title="Mixed",
        tiers=[
            {"name": "Cheap later", "price_paise": 19900, "sale_starts_at": later},
            {"name": "VIP", "price_paise": 199900},
            {"name": "General", "price_paise": 99900},
        ],
    )
    await insert_event(
        oid,
        title="Not yet",
        starts_in=timedelta(days=11),
        tiers=[{"name": "General", "sale_starts_at": later}],
    )
    anon = await make_client("anon")
    items = {e["title"]: e for e in (await anon.get(PUBLIC)).json()["items"]}

    assert items["Mixed"]["price_from_paise"] == 99900
    assert items["Mixed"]["sale_opens_at"] is None
    assert items["Not yet"]["price_from_paise"] is None
    assert items["Not yet"]["sale_opens_at"] is not None


# --- Event page ---------------------------------------------------------------------------


async def test_draft_is_404_for_the_public_and_visible_to_its_owner_and_admins(
    make_client: ClientFactory,
) -> None:
    owner = await make_client("organiser")
    draft = await insert_event(await me_id(owner), status=EventStatus.DRAFT)
    url = f"{PUBLIC}/{draft.slug}"

    assert (await (await make_client("anon")).get(url)).status_code == 404
    assert (await (await make_client("buyer")).get(url)).status_code == 404
    assert (await (await make_client("organiser")).get(url)).status_code == 404
    assert (await (await make_client("anon")).get(f"{PUBLIC}/no-such-event")).status_code == 404

    mine = await owner.get(url)
    assert mine.status_code == 200 and mine.json()["is_preview"] is True
    admin = await (await make_client("admin")).get(url)
    assert admin.status_code == 200 and admin.json()["status"] == "draft"


async def test_cancelled_and_ended_events_still_have_a_page(make_client: ClientFactory) -> None:
    org = await make_client("organiser")
    oid = await me_id(org)
    cancelled = await insert_event(oid, status=EventStatus.CANCELLED)
    ended = await insert_event(oid, starts_in=timedelta(days=-3))
    anon = await make_client("anon")

    page = (await anon.get(f"{PUBLIC}/{cancelled.slug}")).json()
    assert page["status"] == "cancelled" and page["has_ended"] is False
    assert [t["sale_state"] for t in page["tiers"]] == ["ended"]  # nothing on sale
    assert page["price_from_paise"] is None

    page = (await anon.get(f"{PUBLIC}/{ended.slug}")).json()
    assert page["status"] == "published" and page["has_ended"] is True
    assert page["is_preview"] is False


async def test_event_page_shows_tiers_in_order_with_local_times(
    make_client: ClientFactory,
) -> None:
    org = await make_client("organiser")
    start = datetime(NOW.year + 1, 1, 24, 14, 30, tzinfo=UTC)  # 8:00 PM IST
    event = await insert_event(
        await me_id(org),
        starts_at=start,
        tiers=[
            {"name": "Balcony", "price_paise": 60000},
            {"name": "Stalls", "price_paise": 120000, "sale_starts_at": NOW + timedelta(days=1)},
        ],
    )
    page = (await (await make_client("anon")).get(f"{PUBLIC}/{event.slug}")).json()

    assert page["starts_at"] == start.strftime("%Y-%m-%dT%H:%M:%SZ")
    assert page["starts_at_local"] == f"{NOW.year + 1}-01-24T20:00:00"
    assert page["timezone"] == "Asia/Kolkata"
    assert [(t["name"], t["sale_state"]) for t in page["tiers"]] == [
        ("Balcony", "on_sale"),
        ("Stalls", "not_started"),
    ]
    assert page["tiers"][1]["sale_starts_at_local"] is not None


async def test_public_responses_leak_no_promo_codes_emails_or_internal_ids(
    make_client: ClientFactory,
) -> None:
    org = await make_client("organiser")
    me = (await org.get("/api/auth/me")).json()
    base = "/api/organiser/events"
    created = await org.post(
        base,
        json={
            "title": "Secret Sale Show",
            "category": "comedy",
            "venue_name": "The Chuckle Cellar",
            "city": "Mumbai",
            "starts_at_local": (NOW + timedelta(days=9)).strftime("%Y-%m-%dT20:00"),
            "ends_at_local": (NOW + timedelta(days=9)).strftime("%Y-%m-%dT22:00"),
            "capacity": 100,
        },
    )
    event = created.json()
    await org.post(
        f"{base}/{event['id']}/tiers",
        json={"name": "General", "price_paise": 49900, "quantity": 50},
    )
    await org.post(
        f"{base}/{event['id']}/promo-codes",
        json={"code": "HUSH-HUSH", "kind": "percent", "value": 20},
    )
    assert (await org.post(f"{base}/{event['id']}/publish")).status_code == 200

    anon = await make_client("anon")
    for resp in (
        await anon.get(PUBLIC),
        await anon.get(f"{PUBLIC}/{event['slug']}"),
        await anon.get(f"{PUBLIC}/filters"),
    ):
        assert resp.status_code == 200
        text = resp.text
        for secret in ("HUSH-HUSH", "promo", me["email"], me["id"], event["id"], "organiser"):
            assert secret not in text, f"{secret!r} leaked in {resp.url}"
    page = (await anon.get(f"{PUBLIC}/{event['slug']}")).json()
    assert "quantity" not in page["tiers"][0] and "capacity" not in page


# --- Sale state edges ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("now_offset", "expected"),
    [
        (timedelta(seconds=-1), SaleState.NOT_STARTED),  # a second before the sale opens
        (timedelta(0), SaleState.ON_SALE),  # exactly at the opening instant
        (timedelta(hours=5), SaleState.ON_SALE),
        (timedelta(hours=10) - timedelta(seconds=1), SaleState.ON_SALE),  # last second
        (timedelta(hours=10), SaleState.ENDED),  # exactly at the closing instant
    ],
)
def test_sale_state_at_the_window_edges(now_offset: timedelta, expected: SaleState) -> None:
    opens = datetime(2027, 1, 1, 10, 0, tzinfo=UTC)
    event = Event(starts_at=opens + timedelta(days=3), status=EventStatus.PUBLISHED)
    tier = TicketTier(sale_starts_at=opens, sale_ends_at=opens + timedelta(hours=10))
    assert sale_state(tier, event, opens + now_offset) == expected


def test_sale_without_an_end_closes_when_the_event_starts() -> None:
    starts = datetime(2027, 1, 1, 14, 30, tzinfo=UTC)
    event = Event(starts_at=starts, status=EventStatus.PUBLISHED)
    tier = TicketTier(sale_starts_at=None, sale_ends_at=None)
    assert sale_state(tier, event, starts - timedelta(seconds=1)) == SaleState.ON_SALE
    assert sale_state(tier, event, starts) == SaleState.ENDED
    event.status = EventStatus.CANCELLED
    assert sale_state(tier, event, starts - timedelta(days=1)) == SaleState.ENDED


# --- Demo seed ----------------------------------------------------------------------------


async def _counts() -> tuple[int, int, int]:
    async with SessionLocal() as db:
        events = await db.scalar(select(func.count()).select_from(Event))
        tiers = await db.scalar(select(func.count()).select_from(TicketTier))
        published = await db.scalar(
            select(func.count()).select_from(Event).where(Event.status == EventStatus.PUBLISHED)
        )
    return events or 0, tiers or 0, published or 0


async def test_seed_is_idempotent_and_the_demo_organiser_can_log_in(
    make_client: ClientFactory,
) -> None:
    from app.seed import DEMO_EMAIL, seed

    first_password, created, updated = await seed()
    assert (created, updated) == (7, 0)
    counts = await _counts()
    async with SessionLocal() as db:
        tier_ids = set((await db.scalars(select(TicketTier.id))).all())

    second_password, created, updated = await seed()
    assert (created, updated) == (0, 7)
    assert await _counts() == counts  # nothing duplicated
    async with SessionLocal() as db:
        assert set((await db.scalars(select(TicketTier.id))).all()) == tier_ids
        statuses = (await db.scalars(select(Event.status))).all()
    assert sorted(statuses).count(EventStatus.PUBLISHED) == 5
    assert EventStatus.DRAFT in statuses and EventStatus.CANCELLED in statuses

    anon = await make_client("anon")
    listing = (await anon.get(PUBLIC)).json()["items"]
    assert len(listing) == 5 and len({e["city"] for e in listing}) == 5
    assert any(e["cover_url"] for e in listing)
    states = [
        t["sale_state"]
        for e in listing
        for t in (await anon.get(f"{PUBLIC}/{e['slug']}")).json()["tiers"]
    ]
    assert "not_started" in states

    # Only the latest password works.
    login = {"email": DEMO_EMAIL, "password": first_password}
    assert (await anon.post("/api/auth/login", json=login)).status_code == 401
    login["password"] = second_password
    assert (await anon.post("/api/auth/login", json=login)).status_code == 200
    assert (await anon.get("/api/organiser/events")).status_code == 200


async def test_seed_refuses_to_run_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.seed import seed

    monkeypatch.setattr(get_settings(), "app_env", "production")
    with pytest.raises(SystemExit, match="development"):
        await seed()
    assert await _counts() == (0, 0, 0)
