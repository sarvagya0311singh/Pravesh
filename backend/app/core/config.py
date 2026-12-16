"""Application settings, read from environment variables and the repo-root `.env` file."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> repo root is three levels up from `app/`
REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "Pravesh"

    database_url: str = "postgresql+asyncpg://pravesh:pravesh@localhost:5432/pravesh"
    redis_url: str = "redis://localhost:6379/0"

    # Comma-separated list of allowed browser origins (the Vite dev server by default).
    # Also used by the Origin check on non-GET requests (CSRF protection, D-020).
    cors_origins: str = "http://localhost:5180"

    # Where the browser app lives; Google sign-in redirects back here.
    frontend_url: str = "http://localhost:5180"

    # Session cookie (D-020). The cookie is always Secure outside development.
    session_cookie_secure: bool = False

    # Google sign-in (D-023). Optional: disabled unless both id and secret are set.
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_url: str = "http://localhost:5180/api/auth/google/callback"

    # Uploaded files (D-028b). "local" keeps them on disk under media_root, served at
    # /media; a cloud backend (S3-compatible) is added at deployment.
    storage_backend: str = "local"

    # How long a seat hold lasts before its seats are released (D-036).
    hold_minutes: int = 10
    media_root: Path = REPO_ROOT / "media"

    # Razorpay, TEST MODE ONLY (D-045). Empty = payments aren't set up: the payment
    # endpoints answer with a clear error instead. A key that isn't a test key stops the app
    # from starting (see _test_mode_only).
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # QR ticket signing (D-049): an Ed25519 private key (base64 of its 32 raw bytes) and the
    # one-byte id printed into each token. `make ticket-key` prints a new pair. Empty in
    # development = a key is generated into ticket_key_file (git-ignored) on first use.
    ticket_signing_key: str = ""
    ticket_key_id: int = Field(default=1, ge=1, le=255)
    ticket_key_file: Path = REPO_ROOT / ".ticket-signing-key"

    # Email (D-050). With no Resend key, emails are written as files into email_outbox_dir
    # (git-ignored) instead of being sent. Without a verified domain, Resend's test sender
    # can only send to the address of your own Resend account (see README).
    resend_api_key: str = ""
    email_from: str = "Pravesh <onboarding@resend.dev>"
    email_outbox_dir: Path = REPO_ROOT / "outbox"

    @model_validator(mode="after")
    def _test_mode_only(self) -> Settings:
        """Refuse to start with live Razorpay keys (CLAUDE.md: Razorpay in test mode only)."""
        any_set = self.razorpay_key_id or self.razorpay_key_secret or self.razorpay_webhook_secret
        if any_set and not self.razorpay_key_id.startswith("rzp_test_"):
            raise ValueError(
                "RAZORPAY_KEY_ID must be a test key (starting with rzp_test_). Pravesh only "
                "runs Razorpay in test mode; remove live keys from .env."
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def cookie_secure(self) -> bool:
        return self.session_cookie_secure or not self.is_development

    @property
    def razorpay_enabled(self) -> bool:
        """Creating orders and checking payments needs the key id and secret."""
        return bool(self.razorpay_key_id and self.razorpay_key_secret)

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()
