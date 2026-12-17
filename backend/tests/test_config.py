"""Settings rules for production (D-070) and the end-to-end test mode (D-069)."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.core.config import Settings

STRONG = {
    "app_env": "production",
    "database_url": "postgresql+asyncpg://pravesh:Xk3v9Qm2Lp8Rt5Wz@postgres:5432/pravesh",
    "ticket_signing_key": "2osYCqKTmVN7PHG_eytN83QxJyStX4wxMUFA60Scu-8=",
    "razorpay_key_id": "rzp_test_ABCDEF",
    "razorpay_key_secret": "abcdefghijklmnop",
    "razorpay_webhook_secret": "w3bh00k-s3cret-value",
    "frontend_url": "https://pravesh.vercel.app",
    "cors_origins": "https://pravesh.vercel.app",
}


def settings(**values: Any) -> Settings:
    return Settings(_env_file=None, **values)


def test_production_starts_with_real_settings() -> None:
    s = settings(**STRONG)
    assert s.cookie_secure is True


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"ticket_signing_key": ""}, "TICKET_SIGNING_KEY is missing"),
        (
            {"database_url": "postgresql+asyncpg://pravesh:pravesh@localhost:5432/pravesh"},
            "database password",
        ),
        (
            {"database_url": "postgresql+asyncpg://p:change-me-please-now@db/pravesh"},
            "database password",
        ),
        ({"razorpay_key_secret": ""}, "RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET"),
        ({"razorpay_webhook_secret": "short"}, "RAZORPAY_WEBHOOK_SECRET"),
        ({"frontend_url": "http://pravesh.example"}, "must be https"),
        ({"cors_origins": "https://ok.example,http://localhost:5180"}, "must be https"),
        ({"razorpay_key_id": "rzp_live_ABCDEF"}, "test key"),
    ],
)
def test_production_refuses_development_defaults(change: dict[str, str], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        settings(**{**STRONG, **change})


def test_development_keeps_its_easy_defaults() -> None:
    s = settings(
        app_env="development",
        database_url="postgresql+asyncpg://pravesh:pravesh@localhost:5432/pravesh",
        ticket_signing_key="",
        razorpay_key_id="",
        razorpay_key_secret="",
        razorpay_webhook_secret="",
    )
    assert s.cookie_secure is False


def test_test_mode_needs_a_throwaway_database() -> None:
    with pytest.raises(ValidationError, match="_test or _e2e"):
        settings(app_env="test", database_url="postgresql+asyncpg://u:p@localhost/pravesh")
    ok = settings(app_env="test", database_url="postgresql+asyncpg://u:p@localhost/pravesh_e2e")
    assert ok.cookie_secure is False


def test_unknown_environments_are_refused() -> None:
    with pytest.raises(ValidationError):
        settings(app_env="staging")
