"""Friendly error pages. They never query the database, so they render when it is the thing that failed."""

import logging
from urllib.parse import quote

from fastapi import FastAPI, Request, Response
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from app import i18n
from app.headers import SECURITY_HEADERS
from app.web import render

logger = logging.getLogger(__name__)

KNOWN = (404, 413, 500, 503)  # the others get the general message


def _error_page(request: Request, status_code: int, headers: dict | None = None):
    lang = i18n.lang_of(request.scope["path"])
    name = str(status_code) if status_code in KNOWN else "other"
    context = {
        "title": i18n.t(lang, f"error.{name}.title"),
        "message": i18n.t(lang, f"error.{name}.message"),
        "switch": {"en": "/", "de": "/de"},  # the same page may not exist in the other language
    }
    response = render(request, "pages/error.html", context, status_code)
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
