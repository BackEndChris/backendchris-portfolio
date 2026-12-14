"""Friendly error pages. They never query the database, so they render when it is the thing that failed."""

import logging
from urllib.parse import quote

from fastapi import FastAPI, Request, Response
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from app.headers import SECURITY_HEADERS
from app.web import render

logger = logging.getLogger(__name__)

MESSAGES = {
    404: ("Page not found", "There is nothing at this address."),
    413: ("Too large", "What you sent is too large. Go back and choose a smaller file."),
    503: ("Temporarily unavailable", "The site cannot load its content right now. Please try again shortly."),
    500: ("Something went wrong", "An unexpected error occurred. Please try again."),
}


def _error_page(request: Request, status_code: int, headers: dict | None = None):
    title, message = MESSAGES.get(status_code, ("Request not possible", "This request cannot be handled."))
    response = render(request, "pages/error.html", {"title": title, "message": message}, status_code)
    response.headers.update(headers or {})
    return response


def _without_trailing_slash(request: Request) -> Response:
    """Redirect /about/ to /about with a relative address.

    All leading slashes are collapsed into one, so "//other.example/" cannot become a redirect to another
    site.
    """
    target = quote("/" + request.scope["path"].strip("/"))
    query = request.scope["query_string"].decode("latin-1")
    return Response(status_code=308, headers={"location": f"{target}?{query}" if query else target})


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    def http_error(request: Request, exc: HTTPException):
        path = request.scope["path"]
        if exc.status_code == 404 and path != "/" and path.endswith("/"):
            return _without_trailing_slash(request)
        return _error_page(request, exc.status_code, exc.headers)

    @app.exception_handler(OperationalError)
    def database_unavailable(request: Request, exc: OperationalError):
        logger.error("Database unavailable while serving %s", request.url.path, exc_info=exc)
        return _error_page(request, 503)

    @app.exception_handler(Exception)
    def unexpected(request: Request, exc: Exception):
        # Starlette sends this one from outside every middleware, so the headers are added here.
        return _error_page(request, 500, SECURITY_HEADERS | {"Cache-Control": "no-store"})
