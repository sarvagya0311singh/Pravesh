"""Checkout requests and order responses (D-036, D-037). Prices are always computed by the
server; a request only says which tiers and how many."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.modules.booking.models import MAX_TICKETS_PER_ORDER, OrderStatus


class CheckoutItemIn(BaseModel):
    tier_id: uuid.UUID
    quantity: Annotated[int, Field(ge=1, le=MAX_TICKETS_PER_ORDER)]


class CheckoutIn(BaseModel):
    event_slug: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    items: Annotated[list[CheckoutItemIn], Field(min_length=1, max_length=MAX_TICKETS_PER_ORDER)]
    promo_code: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=20)] = (
        None
    )

    @field_validator("promo_code")
    @classmethod
    def blank_is_none(cls, value: str | None) -> str | None:
        return value.upper() if value else None


class LineOut(BaseModel):
    tier_id: uuid.UUID | None
    tier_name: str
    quantity: int
    unit_price_paise: int
    line_total_paise: int


class QuoteOut(BaseModel):
    items: list[LineOut]
    ticket_count: int
    subtotal_paise: int
    discount_paise: int
    total_paise: int
    promo_code: str | None
    currency: str = "INR"


class OrderEventOut(BaseModel):
    slug: str
    title: str
    starts_at: datetime
    timezone: str
    venue_name: str
    city: str


class OrderOut(QuoteOut):
    id: uuid.UUID
    status: OrderStatus
    hold_expires_at: datetime
    # The server's clock when this response was made, so the countdown can correct for a
    # phone whose clock is off (D-036).
    server_now: datetime
    created_at: datetime
    paid_at: datetime | None
    cancelled_at: datetime | None
    event: OrderEventOut | None
