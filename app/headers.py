"""Security and cache response headers.

The app owns what depends on what its pages load and which responses are versioned. Caddy owns TLS,
Strict-Transport-Security and compression, and also sets X-Content-Type-Options, Referrer-Policy and
X-Frame-Options with the same values (see docs/infra-handoff.md).
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.web import asset_version

SECURITY_HEADERS = {
    # The public pages have no scripts, frames, forms to other sites or third-party files. Anything the
    # admin panel or the demos need must be added here deliberately.
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; img-src 'self' data:; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
}
_VERSION = asset_version()
FOREVER = "public, max-age=31536000, immutable"


def _is_admin(path: str) -> bool:
    return path == "/admin" or path.startswith("/admin/")


def cache_control(path: str, query: bytes, status: int) -> str:
    if status >= 400 or path in ("/health", "/ready") or _is_admin(path):
        return "no-store"
    if path.startswith("/assets/"):
        # Only the exact current version may be kept for good. During a deploy or rollback a page can ask
        # for the other release's version and must not pin the wrong file under that address.
        return FOREVER if query == f"v={_VERSION}".encode() else "no-cache"
    if path.startswith(("/static/", "/media/")):
        return "public, max-age=86400"
    return "no-cache"  # may be stored, but is checked every time, so edited content shows at once


class ResponseHeaders:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(SECURITY_HEADERS)
                headers["Cache-Control"] = cache_control(
                    scope["path"], scope["query_string"], message["status"]
                )
                if _is_admin(scope["path"]):
                    headers["X-Robots-Tag"] = "noindex"
            await send(message)

        await self.app(scope, receive, send_with_headers)
