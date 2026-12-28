"""Application settings, read from environment variables and the repo-root `.env` file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

# backend/app/core/config.py -> repo root is three levels up from `app/`
REPO_ROOT = Path(__file__).resolve().parents[3]


WEAK_PASSWORDS = frozenset({"pravesh", "postgres", "password", "secret", "admin"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # A bad setting's value is never echoed in the error: DATABASE_URL holds a password.
        hide_input_in_errors=True,
    )

    # development (your machine), test (the end-to-end tests: turns on the fake Razorpay and
    # the test-only routes, D-069) or production (strict checks below, D-070).
    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "Pravesh"

    # As copied from Neon (postgresql://...?sslmode=require&channel_binding=require) or the
    # asyncpg form; app/core/dburl.py converts it, with TLS and certificate checks (D-085).
    database_url: str = "postgresql+asyncpg://pravesh:pravesh@localhost:5432/pravesh"
    # Connections kept open, plus extra ones under load. 10 at most is plenty for one
    # process, and far below Neon's limit (112 at 0.25 CU).
    database_pool_size: int = 5
    database_max_overflow: int = 5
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
    # /media. "database" keeps them in Postgres (Render's free plan, whose disk is wiped on
    # every sleep; D-085), also served at /media by the API.
    storage_backend: Literal["local", "database"] = "local"

    # How long a seat hold lasts before its seats are released (D-036).
    hold_minutes: int = 10
    # The Redis fast gate in front of seat reservation (D-067). Off = every checkout goes
    # straight to Postgres (the load test measures both).
    redis_gate_enabled: bool = True
    # The public site as a labelled demo (D-077): a notice on buyer pages, test-payment hints,
    # and a daily job that keeps the sample events upcoming. Read by the frontend at runtime
    # from GET /api/site.
    demo_mode: bool = False
    media_root: Path = REPO_ROOT / "media"
    # Run the ARQ worker inside the API process, started and stopped with the app (D-084):
    # Render's free plan has no background workers. Use it with ONE uvicorn worker (start.sh).
    # Off in development and in docker-compose.prod.yml, which run a separate worker.
    embedded_worker: bool = False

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

    @model_validator(mode="after")
    def _environment_rules(self) -> Settings:
        """APP_ENV=production refuses to start with development defaults (D-070), and
        APP_ENV=test (fake payments, test-only routes) refuses anything but a throwaway
        database, so it can't be switched on against real data by mistake (D-069)."""
        problems: list[str] = []
        database = make_url(self.database_url)
        if self.app_env == "production":
            if not self.ticket_signing_key:
                problems.append("TICKET_SIGNING_KEY is missing (make ticket-key).")
            password = database.password or ""
            if len(password) < 16 or password.lower() in WEAK_PASSWORDS or "change" in password:
                problems.append(
                    "The database password in DATABASE_URL is weak (16+ random characters)."
                )
            if not (self.razorpay_key_id and self.razorpay_key_secret):
                problems.append("RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET (test mode) are missing.")
            if len(self.razorpay_webhook_secret) < 16 or "change" in self.razorpay_webhook_secret:
                problems.append("RAZORPAY_WEBHOOK_SECRET is missing or weak (16+ characters).")
            urls = [self.frontend_url, *self.cors_origin_list]
            if self.google_enabled:
                urls.append(self.google_redirect_url)
            if any(not u.startswith("https://") for u in urls):
                problems.append("FRONTEND_URL, CORS_ORIGINS and GOOGLE_REDIRECT_URL must be https.")
        if self.app_env == "test" and not str(database.database).endswith(("_test", "_e2e")):
            problems.append(
                "APP_ENV=test only runs against a database whose name ends in _test or _e2e."
            )
        if problems:
            raise ValueError(f"APP_ENV={self.app_env}: " + " ".join(problems))
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def cookie_secure(self) -> bool:
        """Always Secure in production; elsewhere only if asked (the end-to-end tests run
        on plain http://localhost)."""
        return self.session_cookie_secure or self.app_env == "production"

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
