from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.db import create_db_engine
from app.errors import install_error_handlers
from app.headers import ResponseHeaders
from app.routers import admin, admin_content, health, public
from app.web import APP_DIR, ASSETS_DIR


def create_app(settings: Settings | None = None) -> FastAPI:
    """App factory. Run with: uvicorn --factory app.main:create_app"""
    settings = settings or get_settings()
    # Creating an engine does not connect, so the app starts (and /health works) even if the DB is down.
    engine = create_db_engine(settings.database_url.get_secret_value(), settings.db_connect_timeout_seconds)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    # No public API docs on the portfolio itself; it is a server-rendered site.
    app = FastAPI(
        title="backendchris-portfolio",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # Starlette's own slash redirect is absolute and built from the visitor's Host header.
        redirect_slashes=False,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.include_router(health.router)
    app.include_router(public.router)
    app.include_router(admin.login_router)
    app.include_router(admin_content.protected)  # the panel's pages and the content editing
    # assets/ holds the built stylesheet (see scripts/tailwind.py); static/ holds committed images.
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR, check_dir=False), name="assets")
    app.mount("/static", StaticFiles(directory=APP_DIR / "static", check_dir=False), name="static")
    install_error_handlers(app)
    app.add_middleware(ResponseHeaders)
    return app
