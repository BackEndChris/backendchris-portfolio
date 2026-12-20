"""The administrative boundary: everything that needs a login or changes state lives under /admin.

Infra restricts `/admin*` to the owner's address at Caddy (see docs/infra-handoff.md). That only protects
what is under that prefix, so a route added anywhere else must fail here until someone decides, on purpose,
where it belongs.
"""

import re

import pytest
from fastapi.routing import APIRoute
from starlette.routing import Mount

from app.routers import admin
from tests.test_admin import client, recovery_codes  # noqa: F401

GUARDS = {admin.current_session, admin.require_csrf, admin.require_same_origin, admin.require_enabled}

# Every public route. The German pages are the same handlers under /de. A new entry here means a new public,
# read-only page: anything that changes state or needs a session belongs under /admin, not in this list.
PUBLIC = {
    "/",
    "/de",
    "/about",
    "/de/about",
    "/projects",
    "/de/projects",
    "/projects/{slug}",
    "/de/projects/{slug}",
    "/contact",
    "/de/contact",
    "/media/{name}",
    "/privacy",
    "/de/impressum",
    "/de/datenschutz",
    "/robots.txt",
    "/sitemap.xml",
    "/health",
    "/ready",
}
MOUNTS = {"/assets", "/static"}


def is_admin(path: str) -> bool:
    return path == "/admin" or path.startswith("/admin/")


def walk(routes, prefix=""):
    """(full path, route) for every route, with the prefix each include added (FastAPI keeps groups)."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path, route
        elif isinstance(route, Mount):
            yield prefix + route.path, route
        else:
            context = getattr(route, "include_context", None)
            inner = getattr(getattr(route, "original_router", None), "routes", [])
            yield from walk(inner, prefix + (context.prefix if context else ""))


def dependencies(route) -> set:
    found, todo = set(), list(route.dependant.dependencies)
    while todo:
        item = todo.pop()
        found.add(item.call)
        todo.extend(item.dependencies)
    return found


def test_the_walk_sees_the_whole_application(client):  # noqa: F811
    paths = {path for path, _ in walk(client.app.routes)}
    assert {"/admin", "/admin/login", "/de/projects/{slug}", "/assets", "/static"} <= paths


def test_every_route_outside_admin_is_a_listed_public_read_only_page(client):  # noqa: F811
    outside = {}
    for path, route in walk(client.app.routes):
        if is_admin(path):
            continue
        if isinstance(route, Mount):
            assert path in MOUNTS, f"unexpected mounted app at {path}: static files only, listed in MOUNTS"
            continue
        outside[path] = route
        assert route.methods <= {"GET", "HEAD"}, (
            f"{path} changes state outside /admin: {sorted(route.methods)}"
        )
    new, gone = sorted(set(outside) - PUBLIC), sorted(PUBLIC - set(outside))
    assert set(outside) == PUBLIC, f"routes outside /admin changed. New: {new}; gone: {gone}"


def test_nothing_outside_admin_uses_the_session_or_admin_guards(client):  # noqa: F811
    for path, route in walk(client.app.routes):
        if isinstance(route, APIRoute) and not is_admin(path):
            assert not dependencies(route) & GUARDS, f"{path} is an administrative endpoint outside /admin"


def test_every_admin_route_is_guarded_by_construction(client):  # noqa: F811
    admin_routes = [(p, r) for p, r in walk(client.app.routes) if is_admin(p) and isinstance(r, APIRoute)]
    assert len(admin_routes) >= 15
    for path, route in admin_routes:
        found = dependencies(route)
        assert {admin.require_enabled, admin.require_same_origin} <= found, path
        if path != admin.LOGIN_PATH:
            assert {admin.current_session, admin.require_csrf} <= found, path


def test_the_login_pages_are_the_only_unauthenticated_admin_routes(client):  # noqa: F811
    open_routes = {
        (path, method)
        for path, route in walk(client.app.routes)
        if is_admin(path) and isinstance(route, APIRoute) and admin.current_session not in dependencies(route)
        for method in route.methods - {"HEAD"}
    }
    assert open_routes == {(admin.LOGIN_PATH, "GET"), (admin.LOGIN_PATH, "POST")}


def test_the_session_cookie_is_only_ever_sent_to_the_admin_area():
    assert admin.COOKIE_OPTIONS["path"] == "/admin"
    assert admin.COOKIE.startswith("__Secure-") and admin.COOKIE_OPTIONS["secure"] is True


# What the application itself does with spellings of the admin address. Infra's Caddy rule must match all of
# the "served" ones (`path /admin*` does); "refused" are paths the app answers with a plain 404.
SERVED = [
    "/admin",
    "/admin/",
    "/admin/login",
    "/admin/login/",
    "/%61dmin",
    "/ad%6din",
    "/admin%2Flogin",
    "/admin%2flogin",
]
REFUSED = ["/ADMIN", "/Admin/login", "/admin;x=1", "/admin%00", "/admin%5Clogin", "/%2Fadmin"]


@pytest.mark.parametrize("path", SERVED)
def test_spellings_the_app_still_serves_as_admin(client, path):  # noqa: F811
    response = client.get(path)
    assert response.status_code in (200, 303, 308), path
    assert re.search(r"^/admin", response.headers.get("location", "/admin/login")), path


@pytest.mark.parametrize("path", REFUSED)
def test_spellings_the_app_refuses(client, path):  # noqa: F811
    assert client.get(path).status_code == 404, path
