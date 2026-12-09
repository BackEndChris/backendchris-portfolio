"""Friendly error pages. They never query the database, so they render when it is the thing that failed."""

import logging

from fastapi import FastAPI, Request
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from app.web import render

logger = logging.getLogger(__name__)

MESSAGES = {
    404: ("Page not found", "There is nothing at this address."),
    503: ("Temporarily unavailable", "The site cannot load its content right now. Please try again shortly."),
    500: ("Something went wrong", "An unexpected error occurred. Please try again."),
}


def _error_page(request: Request, status_code: int, headers: dict | None = None):
    title, message = MESSAGES.get(status_code, ("Request not possible", "This request cannot be handled."))
    response = render(request, "pages/error.html", {"title": title, "message": message}, status_code)
    response.headers.update(headers or {})
    return response


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    def http_error(request: Request, exc: HTTPException):
        return _error_page(request, exc.status_code, exc.headers)

    @app.exception_handler(OperationalError)
    def database_unavailable(request: Request, exc: OperationalError):
        logger.error("Database unavailable while serving %s", request.url.path, exc_info=exc)
        return _error_page(request, 503)

    @app.exception_handler(Exception)
    def unexpected(request: Request, exc: Exception):
        return _error_page(request, 500)
