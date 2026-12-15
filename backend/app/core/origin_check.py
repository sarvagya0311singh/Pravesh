"""CSRF protection by Origin check (D-020).

The session cookie is SameSite=Lax, and on top of that every state-changing request
(anything but GET, HEAD and OPTIONS) must carry an `Origin` header from the allowed list.
Browsers always send Origin on such requests, so a page on another site cannot make the
user's browser call the API with their cookie. Requests without Origin are rejected too.

Written as plain ASGI middleware (no BaseHTTPMiddleware) so it adds no overhead to streaming.
Paths that are called by servers rather than browsers (the Razorpay webhook, Milestone 6)
go in `exempt_paths`; they authenticate by signature instead.
"""

import json
from collections.abc import Iterable

from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class OriginCheckMiddleware:
    def __init__(
        self, app: ASGIApp, allowed_origins: Iterable[str], exempt_paths: Iterable[str] = ()
    ) -> None:
        self.app = app
        self.allowed = {o.rstrip("/") for o in allowed_origins}
        self.exempt = frozenset(exempt_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] in SAFE_METHODS
            or scope["path"] in self.exempt
        ):
            await self.app(scope, receive, send)
            return

        origin = None
        for name, value in scope["headers"]:
            if name == b"origin":
                origin = value.decode("latin-1").rstrip("/")
                break

        if origin is not None and origin in self.allowed:
            await self.app(scope, receive, send)
            return

        body = json.dumps(
            {"detail": "This request came from a page that isn't allowed to call the API."}
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
