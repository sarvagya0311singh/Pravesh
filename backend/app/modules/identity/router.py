"""Identity HTTP API: /api/auth/* and /api/me/*."""

import hashlib
from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse

from app.core import ratelimit
from app.core.config import get_settings
from app.modules import notify
from app.modules.identity import google, service
from app.modules.identity.dependencies import SESSION_COOKIE, CurrentUser, DbSession
from app.modules.identity.models import User
from app.modules.identity.schemas import (
    ForgotPasswordIn,
    LoginIn,
    MessageOut,
    OrganiserIn,
    PasswordChangeIn,
    ProfileIn,
    ProvidersOut,
    RegisterIn,
    ResetPasswordIn,
    TokenIn,
    UserOut,
)

auth_router = APIRouter(prefix="/api/auth", tags=["auth"])
me_router = APIRouter(prefix="/api/me", tags=["me"])

# D-022 limits
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 15 * 60
# D-070: failed logins for one email from any IP (an attacker with many IPs).
LOGIN_MAX_FAILURES_PER_EMAIL = 20
LOGIN_EMAIL_WINDOW_SECONDS = 60 * 60
REGISTER_MAX_PER_IP = 10
REGISTER_WINDOW_SECONDS = 60 * 60
# D-051 limits
VERIFY_RESEND_MAX = 3  # per user per hour
RESET_MAX_PER_EMAIL = 3  # per hour; over it, the same answer but no email
RESET_MAX_PER_IP = 10  # per hour; over it, 429
LINK_WINDOW_SECONDS = 60 * 60
# Milestone 11: password changes, counted per user (every attempt).
PASSWORD_CHANGE_MAX = 5
PASSWORD_CHANGE_WINDOW_SECONDS = 15 * 60
NO_PASSWORD = (
    "Your account signs in with Google and has no password yet. "
    "Use “Set a password” to get a link by email."
)

WRONG_LOGIN = "Wrong email or password."
EMAIL_TAKEN = "An account with this email already exists. Log in instead."
BAD_LINK = "This link has expired or was already used. Ask for a new one."
RESET_SENT = (
    "If an account exists for that email, we've sent a link to reset the password. "
    "It works for 1 hour."
)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _email_key(email: str) -> str:
    return hashlib.sha256(email.encode()).hexdigest()[:32]


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(service.SESSION_LIFETIME.total_seconds()),
        path="/",
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, secure=get_settings().cookie_secure, samesite="lax"
    )


async def _start_session(db: DbSession, request: Request, response: Response, user: User) -> None:
    token = await service.create_session(
        db, user, user_agent=request.headers.get("user-agent"), ip=_client_ip(request)
    )
    _set_session_cookie(response, token)


def _too_many(seconds: int, what: str) -> HTTPException:
    minutes = max(1, -(-seconds // 60))
    unit = "minute" if minutes == 1 else "minutes"
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"{what} Try again in {minutes} {unit}.",
        headers={"Retry-After": str(seconds)},
    )


# --- Email and password -----------------------------------------------------------------


@auth_router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterIn, request: Request, response: Response, db: DbSession
) -> UserOut:
    key = f"register:{_client_ip(request)}"
    if await ratelimit.hit(key, REGISTER_WINDOW_SECONDS) > REGISTER_MAX_PER_IP:
        raise _too_many(await ratelimit.retry_after(key), "Too many sign-ups from this network.")
    try:
        user = await service.register(db, name=body.name, email=body.email, password=body.password)
    except service.EmailTakenError:
        raise HTTPException(status.HTTP_409_CONFLICT, EMAIL_TAKEN) from None
    await notify.send_soon(db)  # the verify email (D-051)
    await _start_session(db, request, response, user)
    return UserOut.from_user(user)


@auth_router.post("/login")
async def login(body: LoginIn, request: Request, response: Response, db: DbSession) -> UserOut:
    key = f"login:{_email_key(body.email)}:{_client_ip(request)}"
    email_key = f"login-email:{_email_key(body.email)}"
    if await ratelimit.hits(key) >= LOGIN_MAX_FAILURES:
        raise _too_many(await ratelimit.retry_after(key), "Too many failed attempts.")
    if await ratelimit.hits(email_key) >= LOGIN_MAX_FAILURES_PER_EMAIL:
        raise _too_many(
            await ratelimit.retry_after(email_key), "Too many failed attempts for this account."
        )
    user = await service.authenticate(db, email=body.email, password=body.password)
    if user is None:
        await ratelimit.hit(key, LOGIN_WINDOW_SECONDS)
        await ratelimit.hit(email_key, LOGIN_EMAIL_WINDOW_SECONDS)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, WRONG_LOGIN)
    # Only this network's count is cleared: a correct password from one place doesn't hand
    # an attacker elsewhere a fresh set of guesses (the per-email window just runs out).
    await ratelimit.reset(key)
    await _start_session(db, request, response, user)
    return UserOut.from_user(user)


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    db: DbSession,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> None:
    if token:
        await service.delete_session(db, token)
    _clear_session_cookie(response)


@auth_router.get("/me")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.from_user(user)


@auth_router.get("/providers")
async def providers() -> ProvidersOut:
    return ProvidersOut(google=get_settings().google_enabled)


# --- Email verification and password reset (D-024, D-051) ---------------------------------


@auth_router.post("/verify-email")
async def verify_email(body: TokenIn, db: DbSession) -> UserOut:
    try:
        user = await service.verify_email(db, body.token)
    except service.InvalidLinkError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, BAD_LINK) from None
    return UserOut.from_user(user)


@auth_router.post("/verify-email/resend", status_code=status.HTTP_202_ACCEPTED)
async def resend_verification(user: CurrentUser, db: DbSession) -> MessageOut:
    if user.email_verified_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Your email is already verified.")
    key = f"verify-resend:{user.id}"
    if await ratelimit.hit(key, LINK_WINDOW_SECONDS) > VERIFY_RESEND_MAX:
        raise _too_many(await ratelimit.retry_after(key), "We've sent a few links already.")
    try:
        await service.resend_verification(db, user)
    except service.AlreadyVerifiedError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Your email is already verified.") from None
    await notify.send_soon(db)
    return MessageOut(message=f"We've sent a new link to {user.email}. It works for 24 hours.")


@auth_router.post("/password-reset", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(body: ForgotPasswordIn, request: Request, db: DbSession) -> MessageOut:
    """Always the same answer, whether or not the account exists (D-051)."""
    ip_key = f"reset-ip:{_client_ip(request)}"
    if await ratelimit.hit(ip_key, LINK_WINDOW_SECONDS) > RESET_MAX_PER_IP:
        raise _too_many(await ratelimit.retry_after(ip_key), "Too many reset requests.")
    email_key = f"reset-email:{_email_key(body.email)}"
    if await ratelimit.hit(email_key, LINK_WINDOW_SECONDS) <= RESET_MAX_PER_EMAIL:
        await service.request_password_reset(db, body.email)
        await notify.send_soon(db)
    return MessageOut(message=RESET_SENT)


@auth_router.post("/password-reset/confirm")
async def reset_password(
    body: ResetPasswordIn,
    db: DbSession,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> MessageOut:
    try:
        await service.reset_password(db, body.token, body.password, keep_session=token)
    except service.InvalidLinkError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, BAD_LINK) from None
    return MessageOut(message="Your password is changed. You're logged out everywhere else.")


# --- Google (D-023) ----------------------------------------------------------------------


def _frontend(path: str) -> str:
    return get_settings().frontend_url.rstrip("/") + path


def _google_failed(reason: str) -> RedirectResponse:
    response = RedirectResponse(_frontend(f"/login?error=google&reason={reason}"), status_code=302)
    response.delete_cookie(google.STATE_COOKIE, path=google.STATE_COOKIE_PATH)
    return response


@auth_router.get("/google/login")
async def google_login() -> RedirectResponse:
    settings = get_settings()
    if not settings.google_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Google sign-in isn't set up.")
    try:
        url, state = await google.start_login()
    except Exception:
        return _google_failed("google_error")
    response = RedirectResponse(url, status_code=302)
    response.set_cookie(
        google.STATE_COOKIE,
        state,
        max_age=google.STATE_TTL_SECONDS,
        path=google.STATE_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    return response


@auth_router.get("/google/callback")
async def google_callback(
    request: Request,
    db: DbSession,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    state_cookie: Annotated[str | None, Cookie(alias=google.STATE_COOKIE)] = None,
) -> RedirectResponse:
    if not get_settings().google_enabled:
        return _google_failed("disabled")
    try:
        stored = await google.consume_state(state, state_cookie)
        if error or not code:
            raise service.GoogleSignInError("cancelled")
        identity = await google.exchange_code(
            code, verifier=stored["verifier"], nonce=stored["nonce"]
        )
        user = await service.sign_in_with_google(db, identity)
    except service.GoogleSignInError as exc:
        return _google_failed(exc.reason)

    response = RedirectResponse(_frontend("/account"), status_code=302)
    response.delete_cookie(google.STATE_COOKIE, path=google.STATE_COOKIE_PATH)
    await _start_session(db, request, response, user)
    return response


# --- Me ----------------------------------------------------------------------------------


@me_router.post("/organiser")
async def become_organiser(body: OrganiserIn, user: CurrentUser, db: DbSession) -> UserOut:
    user = await service.become_organiser(db, user, body.organiser_name)
    return UserOut.from_user(user)


@me_router.patch("")
async def update_profile(body: ProfileIn, user: CurrentUser, db: DbSession) -> UserOut:
    user = await service.update_profile(
        db, user, name=body.name, organiser_name=body.organiser_name
    )
    return UserOut.from_user(user)


@me_router.post("/password")
async def change_password(
    body: PasswordChangeIn,
    user: CurrentUser,
    db: DbSession,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> MessageOut:
    key = f"password-change:{user.id}"
    if await ratelimit.hit(key, PASSWORD_CHANGE_WINDOW_SECONDS) > PASSWORD_CHANGE_MAX:
        raise _too_many(await ratelimit.retry_after(key), "Too many password changes.")
    try:
        await service.change_password(
            db, user, current=body.current_password, new=body.new_password, keep_session=token
        )
    except service.NoPasswordError:
        raise HTTPException(status.HTTP_409_CONFLICT, NO_PASSWORD) from None
    return MessageOut(message="Your password is changed. You're logged out everywhere else.")
