"""Payment requests and responses (D-043)."""

import uuid
from typing import Annotated

from pydantic import BaseModel, StringConstraints

RazorpayId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class Prefill(BaseModel):
    name: str
    email: str


class PayOut(BaseModel):
    """Everything Razorpay Checkout needs. key_id is public by design; the secret never
    leaves the server."""

    order_id: uuid.UUID
    key_id: str
    razorpay_order_id: str
    amount: int
    currency: str
    name: str
    description: str
    prefill: Prefill
    # Seconds left on the hold: Checkout stops accepting the payment after this.
    timeout: int


class VerifyIn(BaseModel):
    """What Checkout's success handler receives, passed on by the browser."""

    razorpay_order_id: RazorpayId
    razorpay_payment_id: RazorpayId
    razorpay_signature: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)
    ]


class VerifyOut(BaseModel):
    order_id: uuid.UUID
    # "paid", or "processing" while Razorpay hasn't captured it yet; otherwise the order's
    # status (e.g. "refund_pending" for a late payment whose seats were gone).
    status: str
