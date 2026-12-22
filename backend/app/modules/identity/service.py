"""Identity business logic. Routers and the CLI call these; each function is one unit of work."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import FieldError
from app.modules import notify
from app.modules.identity.models import (
    AuthToken,
    OAuthAccount,
    Role,
    Session,
    TokenPurpose,
    User,
)
from app.modules.identity.security import (
    hash_password_async,
    hash_token,
    new_session_token,
    verify_password_async,
)

SESSION_LIFETIME = timedelta(days=14)
VERIFY_LINK_LIFETIME = timedelta(hours=24)  # D-051
RESET_LINK_LIFETIME = timedelta(hours=1)  # D-051
LAST_SEEN_INTERVAL = timedelta(hours=1)
GOOGLE = "google"


class EmailTakenError(Exception):
    """An account with this email already exists."""


class InvalidLinkError(Exception):
    """A verify or reset link that is unknown, expired, already used or for another purpose."""


class AlreadyVerifiedError(Exception):
    """The email address is verified already."""


class GoogleSignInError(Exception):
    """Google sign-in could not be completed; `reason` is a short code for the frontend."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def utcnow() -> datetime:
    return datetime.now(UTC)


# --- Users -------------------------------------------------------------------------------


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    return await db.scalar(select(User).where(User.email == email.lower()))


async def register(db: AsyncSession, *, name: str, email: str, password: str) -> User:
    """Create a buyer account. Raises EmailTakenError if the email is in use."""
    if await get_user_by_email(db, email) is not None:
        raise EmailTakenError
    user = User(
        name=name,
        email=email.lower(),
        password_hash=await hash_password_async(password),
        role=Role.BUYER,
    )
    db.add(user)
    try:
        await db.flush()
        # The verify email is queued in the sign-up transaction (D-050); the caller starts
        # sending it after the commit (notify.send_soon).
        await _queue_link_email(db, user, TokenPurpose.VERIFY_EMAIL)
        await db.commit()
    except IntegrityError as exc:  # two sign-ups with the same email at the same moment
        await db.rollback()
        raise EmailTakenError from exc
    await db.refresh(user)
    return user


async def authenticate(db: AsyncSession, *, email: str, password: str) -> User | None:
    """Return the user if the email and password match an active account, else None.

    Always runs one argon2 verification so timing doesn't reveal whether the email exists.
    """
    user = await get_user_by_email(db, email)
    ok, new_hash = await verify_password_async(password, user.password_hash if user else None)
    if user is None or not ok or not user.is_active:
        return None
    if new_hash is not None:  # cost parameters changed since this hash was made
        user.password_hash = new_hash
        await db.commit()
    return user


async def become_organiser(db: AsyncSession, user: User, organiser_name: str) -> User:
    """Switch a buyer to organiser mode (D-021). Organisers and admins keep their role and
    only update their organiser display name."""
    user.organiser_name = organiser_name
    if user.role == Role.BUYER:
        user.role = Role.ORGANISER
    await db.commit()
    await db.refresh(user)
    return user


async def update_profile(
    db: AsyncSession, user: User, *, name: str | None, organiser_name: str | None
) -> User:
    """Account settings: the display name, and the organiser name for organisers and admins.
    A buyer becomes an organiser through `become_organiser`, not here."""
    if organiser_name is not None and user.role == Role.BUYER:
        raise FieldError(
            "organiser_name", "Only organisers have an organiser name. Start organising first."
        )
    if name is not None:
        user.name = name
    if organiser_name is not None:
        user.organiser_name = organiser_name
    await db.commit()
    await db.refresh(user)
    return user


class NoPasswordError(Exception):
    """A Google-only account: there is no current password to check."""


async def change_password(
    db: AsyncSession, user: User, *, current: str, new: str, keep_session: str | None
) -> None:
    """Change the password after checking the current one. Every other session is logged out
    (this one stays) and unused reset links stop working."""
    if user.password_hash is None:
        raise NoPasswordError
    ok, _ = await verify_password_async(current, user.password_hash)
    if not ok:
        raise FieldError("current_password", "That isn't your current password.")
    user.password_hash = await hash_password_async(new)
    now = utcnow()
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == TokenPurpose.PASSWORD_RESET,
            AuthToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    logout = delete(Session).where(Session.user_id == user.id)
    if keep_session:
        logout = logout.where(Session.token_hash != hash_token(keep_session))
    await db.execute(logout)
    await db.commit()


async def upsert_organiser(
    db: AsyncSession, *, email: str, name: str, organiser_name: str, password: str
) -> tuple[User, bool]:
    """Used only by the development seed (D-032): create an organiser account, or reset an
    existing one's password and organiser name. Returns (user, created)."""
    user = await get_user_by_email(db, email)
    created = user is None
    if user is None:
        user = User(email=email.lower(), name=name, role=Role.ORGANISER)
        db.add(user)
    elif user.role == Role.BUYER:
        user.role = Role.ORGANISER
    user.organiser_name = organiser_name
    user.password_hash = await hash_password_async(password)
    await db.commit()
    await db.refresh(user)
    return user, created


async def ensure_passwordless_organiser(
    db: AsyncSession, *, email: str, name: str, organiser_name: str, strip_password: bool
) -> User:
    """The demo site's organiser (D-077), in the caller's transaction (no commit). It is
    created without a password, so nobody can log in as it. With `strip_password` (in
    production) a password set earlier is removed too, and its sessions end."""
    user = await get_user_by_email(db, email)
    if user is None:
        user = User(
            email=email.lower(), name=name, role=Role.ORGANISER, organiser_name=organiser_name
        )
        db.add(user)
        await db.flush()
    elif user.role == Role.BUYER:
        user.role = Role.ORGANISER
        user.organiser_name = organiser_name
    if strip_password and user.password_hash is not None:
        user.password_hash = None
        await db.execute(delete(Session).where(Session.user_id == user.id))
    return user


async def create_or_promote_admin(
    db: AsyncSession, *, email: str, name: str | None, password: str | None
) -> tuple[User, bool]:
    """Used only by the CLI (D-021). Returns (user, created)."""
    user = await get_user_by_email(db, email)
    if user is not None:
        user.role = Role.ADMIN
        await db.commit()
        return user, False
    if not password:
        raise ValueError("A password is needed to create a new admin account.")
    user = User(
        email=email.lower(),
        name=name or email.split("@")[0],
        password_hash=await hash_password_async(password),
        role=Role.ADMIN,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user, True


# --- Email verification and password reset (D-024, D-051) ---------------------------------

_LINKS = {
    TokenPurpose.VERIFY_EMAIL: (
        "verify-email",
        VERIFY_LINK_LIFETIME,
        notify.NotificationKind.VERIFY_EMAIL,
    ),
    TokenPurpose.PASSWORD_RESET: (
        "reset-password",
        RESET_LINK_LIFETIME,
        notify.NotificationKind.PASSWORD_RESET,
    ),
}


async def _queue_link_email(db: AsyncSession, user: User, purpose: TokenPurpose) -> None:
    """Make a one-time token (only its hash is stored) and queue the email carrying it, in
    the caller's transaction."""
    path, lifetime, kind = _LINKS[purpose]
    token = new_session_token()  # 32 random bytes, URL-safe
    now = utcnow()
    row = AuthToken(
        user_id=user.id,
        purpose=purpose,
        token_hash=hash_token(token),
        created_at=now,
        expires_at=now + lifetime,
    )
    db.add(row)
    await db.flush()
    link = f"{get_settings().frontend_url.rstrip('/')}/{path}?token={token}"
    await notify.queue(
        db, kind, user_id=user.id, ref_id=row.id, payload={"name": user.name, "link": link}
    )


async def _use_token(db: AsyncSession, token: str, purpose: TokenPurpose) -> User:
    """Mark a link used, once: a single conditional UPDATE, so two clicks at the same moment
    can't both succeed. Raises InvalidLinkError."""
    now = utcnow()
    user_id = await db.scalar(
        update(AuthToken)
        .where(
            AuthToken.token_hash == hash_token(token),
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
            AuthToken.expires_at > now,
        )
        .values(used_at=now)
        .returning(AuthToken.user_id)
    )
    user = await db.get(User, user_id) if user_id is not None else None
    if user is None or not user.is_active:
        await db.rollback()
        raise InvalidLinkError
    return user


async def resend_verification(db: AsyncSession, user: User) -> None:
    if user.email_verified_at is not None:
        raise AlreadyVerifiedError
    await _queue_link_email(db, user, TokenPurpose.VERIFY_EMAIL)
    await db.commit()


async def verify_email(db: AsyncSession, token: str) -> User:
    user = await _use_token(db, token, TokenPurpose.VERIFY_EMAIL)
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    await db.commit()
    return user


async def request_password_reset(db: AsyncSession, email: str) -> None:
    """Queue a reset link if an active account has this email. Says nothing either way; the
    caller answers the same in both cases."""
    user = await get_user_by_email(db, email)
    if user is None or not user.is_active:
        return
    await _queue_link_email(db, user, TokenPurpose.PASSWORD_RESET)
    await db.commit()


async def reset_password(
    db: AsyncSession, token: str, password: str, *, keep_session: str | None = None
) -> User:
    """Set a new password from a reset link. Every other session of the user is logged out
    (the one making the request, if it is theirs, stays), other unused reset links stop
    working, and the email counts as verified (the link reached it)."""
    password_hash = await hash_password_async(password)
    user = await _use_token(db, token, TokenPurpose.PASSWORD_RESET)
    now = utcnow()
    user.password_hash = password_hash
    if user.email_verified_at is None:
        user.email_verified_at = now
    await db.execute(
        update(AuthToken)
        .where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == TokenPurpose.PASSWORD_RESET,
            AuthToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    logout = delete(Session).where(Session.user_id == user.id)
    if keep_session:
        logout = logout.where(Session.token_hash != hash_token(keep_session))
    await db.execute(logout)
    await db.commit()
    return user


# --- Sessions ----------------------------------------------------------------------------


async def create_session(
    db: AsyncSession, user: User, *, user_agent: str | None, ip: str | None
) -> str:
    """Start a session and return the raw token for the cookie. Only its hash is stored."""
    token = new_session_token()
    now = utcnow()
    db.add(
        Session(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=now + SESSION_LIFETIME,
            last_seen_at=now,
            user_agent=(user_agent or "")[:512] or None,
            ip=(ip or "")[:45] or None,
        )
    )
    await db.commit()
    return token


async def user_for_token(db: AsyncSession, token: str) -> User | None:
    """The active user behind a session token, or None if it is unknown or expired.

    Touches last_seen_at at most once per hour to avoid a write on every request.
    """
    now = utcnow()
    row = (
        await db.execute(
            select(Session, User)
            .join(User, Session.user_id == User.id)
            .where(Session.token_hash == hash_token(token), Session.expires_at > now)
        )
    ).first()
    if row is None:
        return None
    session, user = row
    if not user.is_active:
        return None
    if now - session.last_seen_at >= LAST_SEEN_INTERVAL:
        session.last_seen_at = now
        await db.commit()
    return user


async def delete_session(db: AsyncSession, token: str) -> None:
    await db.execute(delete(Session).where(Session.token_hash == hash_token(token)))
    await db.commit()


async def delete_expired_sessions(db: AsyncSession) -> int:
    """Daily cleanup (ARQ cron). Expired sessions are already ignored; this just frees space."""
    result = await db.execute(delete(Session).where(Session.expires_at <= utcnow()))
    await db.commit()
    return int(getattr(result, "rowcount", 0) or 0)


# --- Google sign-in (D-023) --------------------------------------------------------------


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
    email_verified: bool
    name: str


async def sign_in_with_google(db: AsyncSession, identity: GoogleIdentity) -> User:
    """Find, link or create the user for a verified Google identity.

    1. A Google account already linked: that user.
    2. A user with the same email: linked only if Google says the email is verified.
    3. Nobody with that email: a new buyer without a password.
    """
    now = utcnow()
    email = identity.email.lower()

    linked = await db.scalar(
        select(User)
        .join(OAuthAccount, OAuthAccount.user_id == User.id)
        .where(OAuthAccount.provider == GOOGLE, OAuthAccount.provider_account_id == identity.sub)
    )
    if linked is not None:
        if not linked.is_active:
            raise GoogleSignInError("inactive")
        return linked

    user = await get_user_by_email(db, email)
    if user is not None:
        if not identity.email_verified:
            # Linking on an unverified email would let anyone take over the account.
            raise GoogleSignInError("unverified_email")
        if not user.is_active:
            raise GoogleSignInError("inactive")
        if user.email_verified_at is None:
            user.email_verified_at = now
    else:
        user = User(
            email=email,
            name=identity.name[:100] or email.split("@")[0],
            password_hash=None,
            role=Role.BUYER,
            email_verified_at=now if identity.email_verified else None,
        )
        db.add(user)
        await db.flush()

    db.add(OAuthAccount(user_id=user.id, provider=GOOGLE, provider_account_id=identity.sub))
    try:
        await db.commit()
    except IntegrityError as exc:  # the same Google account linked twice at the same moment
        await db.rollback()
        raise GoogleSignInError("conflict") from exc
    await db.refresh(user)
    return user


__all__ = [
    "AlreadyVerifiedError",
    "EmailTakenError",
    "GoogleIdentity",
    "GoogleSignInError",
    "InvalidLinkError",
    "authenticate",
    "become_organiser",
    "create_or_promote_admin",
    "create_session",
    "delete_expired_sessions",
    "delete_session",
    "register",
    "request_password_reset",
    "resend_verification",
    "reset_password",
    "sign_in_with_google",
    "user_for_token",
    "utcnow",
    "verify_email",
]
