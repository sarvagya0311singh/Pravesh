"""Domain errors that services raise, turned into HTTP responses in one place.

Services stay free of HTTP details; `install_error_handlers(app)` maps them:
- NotFoundError -> 404, ForbiddenError -> 403, ConflictError -> 409, RuleError -> 422
- FieldError -> 422 shaped like FastAPI's own validation errors, so the frontend shows the
  message next to the right field.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    status_code = 404


class ForbiddenError(DomainError):
    status_code = 403


class ConflictError(DomainError):
    status_code = 409


class RuleError(DomainError):
    """A business rule stops the action (e.g. publishing an incomplete event)."""

    status_code = 422


class FieldError(DomainError):
    """One request field breaks a rule that needs the database to check."""

    status_code = 422

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


async def _handle(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    if isinstance(exc, FieldError):
        detail: object = [{"loc": ["body", exc.field], "msg": exc.message, "type": "value_error"}]
    else:
        detail = exc.message
    return JSONResponse({"detail": detail}, status_code=exc.status_code)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _handle)
