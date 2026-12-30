"""Turn failures into JSON responses that say what went wrong without leaking anything."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError, OperationalError

from app.core.errors import DomainError, TooManyAttemptsError

logger = logging.getLogger("foodloop.errors")


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    def domain_error(_: Request, error: DomainError) -> JSONResponse:
        headers = {}
        if error.status_code == 401:
            headers["WWW-Authenticate"] = "Bearer"
        if isinstance(error, TooManyAttemptsError):
            headers["Retry-After"] = str(error.retry_after)
        return JSONResponse(
            {"detail": error.message}, status_code=error.status_code, headers=headers
        )

    @app.exception_handler(RequestValidationError)
    def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
        # FastAPI's default repeats what was sent, which would include a rejected password.
        problems = [
            {"loc": list(problem["loc"]), "msg": problem["msg"], "type": problem["type"]}
            for problem in error.errors()
        ]
        return JSONResponse({"detail": problems}, status_code=422)

    # The three below are the database refusing something the checks above did not foresee.
    # Only the kind of failure is logged: the message can contain what the user typed.
    # OverflowError is how SQLite, used by the quick tests, refuses a huge number.
    @app.exception_handler(OverflowError)
    @app.exception_handler(DataError)
    def unstorable(request: Request, error: Exception) -> JSONResponse:
        _note(request, error)
        return JSONResponse(
            {"detail": "A number is out of range, or some text cannot be stored"},
            status_code=422,
        )

    @app.exception_handler(IntegrityError)
    def conflicting(request: Request, error: IntegrityError) -> JSONResponse:
        _note(request, error)
        return JSONResponse(
            {"detail": "This conflicts with something saved a moment ago. Refresh and try again"},
            status_code=409,
        )

    @app.exception_handler(OperationalError)
    def database_unavailable(request: Request, error: OperationalError) -> JSONResponse:
        _note(request, error)
        return JSONResponse(
            {"detail": "The database is not available. Try again shortly"},
            status_code=503,
            headers={"Retry-After": "5"},
        )


def _note(request: Request, error: Exception) -> None:
    cause = getattr(error, "orig", None)
    logger.warning(
        "database refused %s %s: %s", request.method, request.url.path, type(cause).__name__
    )
