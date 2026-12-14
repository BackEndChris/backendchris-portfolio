"""The admin panel. Disabled (404) until a key is configured and the account is set up with a code.

Every route added to `protected` requires a session, and every state-changing request to it must also come
from this site and carry the session's CSRF token; a new page gets all of that without doing anything.
"""

import hmac
import logging
from typing import Annotated
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.models import AdminSession
from app.routers.public import Db
from app.services import auth
from app.web import render

logger = logging.getLogger(__name__)

COOKIE = "__Secure-admin_session"
COOKIE_OPTIONS = {"path": "/admin", "secure": True, "httponly": True, "samesite": "strict"}
MAX_FORM_BYTES = 1024 * 1024  # a long case study fits
LOGIN_PATH = "/admin/login"


def require_enabled(request: Request, db: Db) -> str:
    """The secret key, or 404: a site without a set-up account has no admin panel at all."""
    key = request.app.state.settings.admin_secret_key
    if key is None or auth.get_account(db) is None:
        raise HTTPException(status_code=404)
    return key.get_secret_value()


SecretKey = Annotated[str, Depends(require_enabled)]


async def read_form(request: Request) -> dict[str, str]:
    """URL-encoded fields, size-limited. Empty for requests that send no form."""
    if request.method in ("GET", "HEAD"):
        return {}
    if not request.headers.get("content-type", "").startswith("application/x-www-form-urlencoded"):
        raise HTTPException(status_code=415)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_FORM_BYTES:
            raise HTTPException(status_code=413)
    try:
        fields = parse_qs(body.decode(), keep_blank_values=True, max_num_fields=200)
    except ValueError:
        raise HTTPException(status_code=400) from None
    return {name: values[0] for name, values in fields.items()}


Form = Annotated[dict[str, str], Depends(read_form)]


def require_same_origin(request: Request) -> None:
    """Refuse state changes started by another site. Browsers send at least one of these headers."""
    if request.method in ("GET", "HEAD"):
        return
    fetch_site = request.headers.get("sec-fetch-site")
    if fetch_site is not None:
        allowed = fetch_site == "same-origin"
    else:
        allowed = request.headers.get("origin") == request.app.state.settings.site_url
    if not allowed:
        raise HTTPException(status_code=403)


def require_session(request: Request, db: Db, form: Form) -> AdminSession:
    token = request.cookies.get(COOKIE)
    session = auth.find_session(db, token) if token else None
    if session is None:
        raise HTTPException(status_code=303, headers={"location": LOGIN_PATH})
    if request.method not in ("GET", "HEAD"):
        if not hmac.compare_digest(form.get("csrf_token", "").encode(), session.csrf_token.encode()):
            raise HTTPException(status_code=403)
    return session


Current = Annotated[AdminSession, Depends(require_session)]

_common = {"include_in_schema": False, "default_response_class": HTMLResponse}
_guards = [Depends(require_enabled), Depends(require_same_origin)]
login_router = APIRouter(dependencies=_guards, **_common)
protected = APIRouter(dependencies=[*_guards, Depends(require_session)], **_common)


def _login_page(request: Request, error: str = "", status_code: int = 200) -> HTMLResponse:
    return render(request, "admin/login.html", {"error": error}, status_code)


@login_router.get(LOGIN_PATH)
def login_form(request: Request):
    return _login_page(request)


@login_router.post(LOGIN_PATH)
def login(request: Request, db: Db, key: SecretKey, form: Form):
    address = request.client.host if request.client else "unknown"
    if not auth.allow_attempt(db, address):
        return _login_page(request, "Too many attempts. Wait 15 minutes and try again.", 429)
    email, password, code = (form.get(name, "") for name in ("email", "password", "code"))
    if not auth.check_login(db, key, email, password, code):
        logger.warning("Failed admin login from %s", address)
        return _login_page(request, "The email, password or code is not correct.", 401)
    auth.forget_attempts(db, address)
    response = RedirectResponse("/admin", status_code=303)
    response.set_cookie(COOKIE, auth.start_session(db), **COOKIE_OPTIONS)
    return response


@protected.get("/admin")
def dashboard(request: Request, session: Current):
    return render(request, "admin/home.html", {"csrf_token": session.csrf_token})


@protected.post("/admin/logout")
def logout(db: Db, session: Current):
    auth.end_session(db, session)
    response = RedirectResponse(LOGIN_PATH, status_code=303)
    response.delete_cookie(COOKIE, **COOKIE_OPTIONS)
    return response
