"""Google sign-in over OpenID Connect (D-023): authorization-code flow with state, nonce and PKCE.

Authlib builds the PKCE challenge and the authorization URL; joserfc (Authlib's JOSE library)
verifies the ID token's signature and claims against Google's published keys. The token
exchange is a single POST, done with httpx directly.

Flow:
1. /google/login stores {nonce, code_verifier} in Redis under a random `state` (10 minutes,
   single use), puts the same state in a short-lived cookie bound to this browser, and
   redirects to Google.
2. /google/callback requires the query `state` to match the cookie and to exist in Redis
   (deleted on read), exchanges the code with the verifier, verifies the ID token (signature,
   issuer, audience, expiry, nonce) and returns a GoogleIdentity.
"""

import json
import secrets
import time
from typing import Any

import httpx
from authlib.common.urls import add_params_to_uri
from authlib.oauth2.rfc7636 import create_s256_code_challenge
from joserfc import jwt
from joserfc.errors import JoseError
from joserfc.jwk import KeySet

from app.core.config import get_settings
from app.core.redis import redis_client
from app.modules.identity.service import GoogleIdentity, GoogleSignInError

DISCOVERY_URL = "https://accounts.google.com/.well-known/openid-configuration"
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]
STATE_TTL_SECONDS = 600
STATE_COOKIE = "pravesh_oauth_state"
STATE_COOKIE_PATH = "/api/auth/google"
HTTP_TIMEOUT = 10.0
CACHE_SECONDS = 3600

_cache: dict[str, tuple[float, Any]] = {}

# Tests swap in an httpx.MockTransport; None means real network.
transport: httpx.AsyncBaseTransport | None = None


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=HTTP_TIMEOUT, transport=transport)


def _state_key(state: str) -> str:
    return f"oauth:google:{state}"


async def _get_json_cached(url: str) -> Any:
    hit = _cache.get(url)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    async with _client() as client:
        resp = await client.get(url)
        resp.raise_for_status()
        data = resp.json()
    _cache[url] = (time.monotonic() + CACHE_SECONDS, data)
    return data


async def _discovery() -> dict[str, Any]:
    data: dict[str, Any] = await _get_json_cached(DISCOVERY_URL)
    return data


async def start_login() -> tuple[str, str]:
    """Create and store state, nonce and PKCE verifier. Returns (redirect_url, state)."""
    settings = get_settings()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    await redis_client.set(
        _state_key(state),
        json.dumps({"nonce": nonce, "verifier": verifier}),
        ex=STATE_TTL_SECONDS,
    )
    config = await _discovery()
    url = add_params_to_uri(
        config["authorization_endpoint"],
        [
            ("response_type", "code"),
            ("client_id", settings.google_client_id),
            ("redirect_uri", settings.google_redirect_url),
            ("scope", "openid email profile"),
            ("state", state),
            ("nonce", nonce),
            ("code_challenge", create_s256_code_challenge(verifier)),
            ("code_challenge_method", "S256"),
            ("prompt", "select_account"),
        ],
    )
    return url, state


async def consume_state(query_state: str | None, cookie_state: str | None) -> dict[str, str]:
    """Check the callback's state against the cookie and Redis (single use)."""
    if not query_state or not cookie_state:
        raise GoogleSignInError("bad_state")
    if not secrets.compare_digest(query_state, cookie_state):
        raise GoogleSignInError("bad_state")
    raw = await redis_client.getdel(_state_key(query_state))
    if raw is None:
        raise GoogleSignInError("bad_state")
    data: dict[str, str] = json.loads(raw)
    return data


async def exchange_code(code: str, *, verifier: str, nonce: str) -> GoogleIdentity:
    """Swap the authorization code for tokens and return the verified identity."""
    settings = get_settings()
    config = await _discovery()
    try:
        async with _client() as client:
            resp = await client.post(
                config["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "code_verifier": verifier,
                    "redirect_uri": settings.google_redirect_url,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                },
                headers={"Accept": "application/json"},
            )
        resp.raise_for_status()
        id_token = resp.json()["id_token"]
        keys = KeySet.import_key_set(await _get_json_cached(config["jwks_uri"]))
        token = jwt.decode(id_token, keys, algorithms=["RS256"])
        jwt.JWTClaimsRegistry(
            leeway=60,
            iss={"essential": True, "values": ISSUERS},
            aud={"essential": True, "value": settings.google_client_id},
            exp={"essential": True},
            sub={"essential": True},
            nonce={"essential": True, "value": nonce},
        ).validate(token.claims)
    except (httpx.HTTPError, KeyError, ValueError, JoseError) as exc:
        raise GoogleSignInError("google_error") from exc

    claims = token.claims
    email = claims.get("email")
    if not isinstance(email, str) or not email:
        raise GoogleSignInError("no_email")
    return GoogleIdentity(
        sub=str(claims["sub"]),
        email=email.lower(),
        email_verified=claims.get("email_verified") is True,
        name=str(claims.get("name") or ""),
    )
