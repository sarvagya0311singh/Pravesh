"""Request and response models for the organiser events API.

Times in requests are local wall-clock times in the event's time zone (`*_local`, no offset).
Responses carry both the UTC instant and the local time, plus the time zone (D-026).
"""

import re
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from app.modules.events.models import Category, EventStatus, PromoKind
from app.modules.events.timeutil import DEFAULT_TIMEZONE, valid_timezones

MAX_PRICE_PAISE = 100_000_000  # ₹10,00,000 per ticket: a sanity cap, not a business rule
MAX_CAPACITY = 100_000


def _timezone(value: str) -> str:
    if value not in valid_timezones():
        raise ValueError("Choose a valid time zone, like Asia/Kolkata.")
    return value


def _description(value: str) -> str:
    return value.replace("\r\n", "\n").strip()


def _promo_code(value: str) -> str:
    code = value.strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]{3,20}", code):
        raise ValueError("Use 3 to 20 letters, digits or hyphens.")
    return code


def _after(value: datetime | None, info: ValidationInfo, earlier: str, message: str) -> Any:
    """`value` must be after the field `earlier` when both are given in the same request."""
    start = info.data.get(earlier)
    if value is not None and start is not None and value <= start:
        raise ValueError(message)
    return value


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
Description = Annotated[str, StringConstraints(max_length=5000), AfterValidator(_description)]
VenueName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
VenueAddress = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
City = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
TimeZone = Annotated[str, AfterValidator(_timezone)]
Capacity = Annotated[int, Field(ge=1, le=MAX_CAPACITY)]
TierName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
TierDescription = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
PricePaise = Annotated[int, Field(ge=100, le=MAX_PRICE_PAISE)]
Quantity = Annotated[int, Field(ge=1, le=MAX_CAPACITY)]
PromoCodeStr = Annotated[str, AfterValidator(_promo_code)]

ENDS_AFTER = "The event must end after it starts."
SALE_ORDER = "The sale must end after it starts."
VALID_ORDER = "The end of the validity window must be after its start."


# --- Events ------------------------------------------------------------------------------


class EventCreate(BaseModel):
    title: Title
    category: Category
    description: Description = ""
    venue_name: VenueName = ""
    venue_address: VenueAddress = ""
    city: City = ""
    timezone: TimeZone = DEFAULT_TIMEZONE
    starts_at_local: datetime
    ends_at_local: datetime
    capacity: Capacity

    @field_validator("ends_at_local")
    @classmethod
    def check_ends(cls, value: datetime | None, info: ValidationInfo) -> Any:
        return _after(value, info, "starts_at_local", ENDS_AFTER)


class EventUpdate(BaseModel):
    title: Title | None = None
    category: Category | None = None
    description: Description | None = None
    venue_name: VenueName | None = None
    venue_address: VenueAddress | None = None
    city: City | None = None
    timezone: TimeZone | None = None
    starts_at_local: datetime | None = None
    ends_at_local: datetime | None = None
    capacity: Capacity | None = None

    @field_validator("ends_at_local")
    @classmethod
    def check_ends(cls, value: datetime | None, info: ValidationInfo) -> Any:
        return _after(value, info, "starts_at_local", ENDS_AFTER)


# --- Tiers -------------------------------------------------------------------------------


class TierCreate(BaseModel):
    name: TierName
    description: TierDescription = ""
    price_paise: PricePaise
    quantity: Quantity
    sale_starts_at_local: datetime | None = None
    sale_ends_at_local: datetime | None = None

    @field_validator("sale_ends_at_local")
    @classmethod
    def check_sale(cls, value: datetime | None, info: ValidationInfo) -> Any:
        return _after(value, info, "sale_starts_at_local", SALE_ORDER)


class TierUpdate(BaseModel):
    """Only the fields sent change. Send a sale time as null to clear it."""

    name: TierName | None = None
    description: TierDescription | None = None
    price_paise: PricePaise | None = None
    quantity: Quantity | None = None
    sale_starts_at_local: datetime | None = None
    sale_ends_at_local: datetime | None = None

    @field_validator("sale_ends_at_local")
    @classmethod
    def check_sale(cls, value: datetime | None, info: ValidationInfo) -> Any:
        return _after(value, info, "sale_starts_at_local", SALE_ORDER)


class TierOrder(BaseModel):
    tier_ids: list[uuid.UUID]


# --- Promo codes -------------------------------------------------------------------------


def _check_value(kind: PromoKind | None, value: int | None) -> None:
    if kind is None or value is None:
        return
    if kind == PromoKind.PERCENT and not 1 <= value <= 100:
        raise ValueError("A percentage discount must be between 1 and 100.")
    if kind == PromoKind.FLAT and value < 100:
        raise ValueError("A flat discount must be at least ₹1.")


class PromoCreate(BaseModel):
    code: PromoCodeStr
    kind: PromoKind
    # Percent (1-100), or a flat amount in paise (>= 100).
    value: int
    max_uses: Annotated[int, Field(ge=1)] | None = None
    valid_from_local: datetime | None = None
    valid_until_local: datetime | None = None
    is_active: bool = True

    @field_validator("value")
    @classmethod
    def _value(cls, value: int, info: ValidationInfo) -> int:
        _check_value(info.data.get("kind"), value)
        return value

    @field_validator("valid_until_local")
    @classmethod
    def check_valid(cls, value: datetime | None, info: ValidationInfo) -> Any:
        return _after(value, info, "valid_from_local", VALID_ORDER)


class PromoUpdate(BaseModel):
    """Only the fields sent change. Send max_uses or a validity time as null to clear it."""

    code: PromoCodeStr | None = None
    kind: PromoKind | None = None
    value: int | None = None
    max_uses: Annotated[int, Field(ge=1)] | None = None
    valid_from_local: datetime | None = None
    valid_until_local: datetime | None = None
    is_active: bool | None = None

    @field_validator("value")
    @classmethod
    def _value(cls, value: int | None, info: ValidationInfo) -> int | None:
        _check_value(info.data.get("kind"), value)
        return value

    @field_validator("valid_until_local")
    @classmethod
    def check_valid(cls, value: datetime | None, info: ValidationInfo) -> Any:
        return _after(value, info, "valid_from_local", VALID_ORDER)


# --- Responses ---------------------------------------------------------------------------


class TierOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    price_paise: int
    quantity: int
    sale_starts_at: datetime | None
    sale_ends_at: datetime | None
    sale_starts_at_local: datetime | None
    sale_ends_at_local: datetime | None
    sort_order: int
    reserved_count: int  # seats in active holds plus sold (D-035)
    sold_count: int


class PromoOut(BaseModel):
    id: uuid.UUID
    code: str
    kind: PromoKind
    value: int
    max_uses: int | None
    valid_from: datetime | None
    valid_until: datetime | None
    valid_from_local: datetime | None
    valid_until_local: datetime | None
    is_active: bool
    used_count: int


class EventSummary(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    category: Category
    city: str
    timezone: str
    starts_at: datetime
    starts_at_local: datetime
    capacity: int
    status: EventStatus
    tier_count: int
    total_quantity: int


class EventOut(EventSummary):
    organiser_id: uuid.UUID
    description: str
    venue_name: str
    venue_address: str
    ends_at: datetime
    ends_at_local: datetime
    cover_url: str | None
    published_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime
    tiers: list[TierOut]
    promo_codes: list[PromoOut]


# --- Public responses (D-031) ------------------------------------------------------------
# Only what the buyer pages need: no promo codes, no organiser details, no event id.
# `remaining` counts seats not held or sold (D-035).


class PublicTier(BaseModel):
    id: uuid.UUID  # needed to put the tier in a basket
    name: str
    description: str
    price_paise: int
    sale_state: Literal["on_sale", "not_started", "ended", "sold_out"]
    remaining: int
    low_stock: bool  # show "Only N left"
    sale_starts_at: datetime | None
    sale_starts_at_local: datetime | None
    sale_ends_at: datetime | None
    sale_ends_at_local: datetime | None


class PublicEventCard(BaseModel):
    slug: str
    title: str
    category: Category
    venue_name: str
    city: str
    timezone: str
    starts_at: datetime
    starts_at_local: datetime
    ends_at: datetime
    cover_url: str | None
    price_from_paise: int | None  # lowest price on sale now; None when nothing is on sale
    sale_opens_at: datetime | None  # set when nothing is on sale yet but will be


class PublicEventPage(BaseModel):
    items: list[PublicEventCard]
    next_cursor: str | None


class PublicFilters(BaseModel):
    cities: list[str]
    categories: list[Category]


class PublicEvent(BaseModel):
    slug: str
    title: str
    category: Category
    description: str
    venue_name: str
    venue_address: str
    city: str
    timezone: str
    starts_at: datetime
    starts_at_local: datetime
    ends_at: datetime
    ends_at_local: datetime
    status: EventStatus
    has_ended: bool
    is_preview: bool  # a draft shown to its owner or an admin
    cover_url: str | None
    price_from_paise: int | None
    tiers: list[PublicTier]


# --- Change preview (Milestone 11) -------------------------------------------------------


class FieldChangeOut(BaseModel):
    field: str
    label: str
    old: str
    new: str


class ChangePreview(BaseModel):
    """What saving an edit would tell ticket holders: the changes they'd be emailed about
    (empty: no email) and how many people hold a valid ticket."""

    changes: list[FieldChangeOut]
    recipients: int
