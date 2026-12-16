"""Domain errors that services raise, turned into HTTP responses in one place.

Services stay free of HTTP details; `install_error_handlers(app)` maps them:
- NotFoundError -> 404, ForbiddenError -> 403, ConflictError -> 409, RuleError -> 422,
  UnavailableError -> 503, UpstreamError -> 502
- FieldError / FieldsError -> 422 (or the subclass's status) shaped like FastAPI's own
  validation errors, so the frontend shows the message next to the right field.
- `extra` adds top-level fields to the response body (e.g. the id of a blocking order).
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str, *, extra: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.message = message
        # Extra top-level fields for the response, e.g. {"order_id": ...}.
        self.extra = extra or {}


class BadRequestError(DomainError):
    """The request can't be trusted or read (e.g. a bad payment signature)."""

    status_code = 400


class NotFoundError(DomainError):
    status_code = 404


class ForbiddenError(DomainError):
    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class RuleError(DomainError):
    """A business rule stops the action (e.g. publishing an incomplete event)."""

    status_code = 422


class UnavailableError(DomainError):
    """A feature can't work right now (e.g. payments aren't set up)."""

    status_code = 503


class UpstreamError(DomainError):
    """A service we depend on (Razorpay) failed or didn't answer in time."""

    status_code = 502


class FieldError(DomainError):
    """One request field breaks a rule that needs the database to check."""

    status_code = 422

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


class FieldsError(DomainError):
    """Several request parts break a rule at once. `issues` are (location, message) pairs,
    e.g. (("items", "<tier id>"), "Only 2 left for General.")."""

    status_code = 422

    def __init__(self, issues: list[tuple[tuple[str, ...], str]]) -> None:
        super().__init__(issues[0][1] if issues else "Check the highlighted fields.")
        self.issues = issues


async def _handle(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    detail: object
    if isinstance(exc, FieldError):
        detail = [{"loc": ["body", exc.field], "msg": exc.message, "type": "value_error"}]
    elif isinstance(exc, FieldsError):
        detail = [
            {"loc": ["body", *loc], "msg": msg, "type": "value_error"} for loc, msg in exc.issues
        ]
    else:
        detail = exc.message
    return JSONResponse({"detail": detail, **exc.extra}, status_code=exc.status_code)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _handle)
