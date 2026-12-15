import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import create_db_engine
from app.errors import install_error_handlers
from app.headers import ResponseHeaders
from app.routers import admin, admin_content, admin_images, health, public
from app.services import auth
from app.web import APP_DIR, ASSETS_DIR

logger = logging.getLogger(__name__)


def _purge(engine: Engine) -> None:
    with Session(engine) as db:
        auth.purge_expired_attempts(db)


async def _expire_login_attempts(engine: Engine) -> None:
    """At start and then regularly, for as long as the app runs."""
    while True:
        delay = auth.PURGE_INTERVAL
        try:
            await asyncio.to_thread(_purge, engine)
        except Exception as error:  # an unreachable or unmigrated database: try again next time
            logger.warning("Expired login attempts were not deleted: %s", type(error).__name__)
            delay = auth.PURGE_RETRY
        await asyncio.sleep(delay.total_seconds())


def create_app(settings: Settings | None = None) -> FastAPI:
    """App factory. Run with: uvicorn --factory app.main:create_app"""
    settings = settings or get_settings()
    # Creating an engine does not connect, so the app starts (and /health works) even if the DB is down.
    engine = create_db_engine(settings.database_url.get_secret_value(), settings.db_connect_timeout_seconds)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        cleanup = asyncio.create_task(_expire_login_attempts(engine))
        yield
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup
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
    app.include_router(public.pages)
    app.include_router(public.pages, prefix="/de")  # the same pages in German
    app.include_router(admin.login_router)
    app.include_router(admin.protected)
    app.include_router(admin_images.protected)  # before the content pages, whose paths are generic
    app.include_router(admin_content.protected)
    # assets/ holds the built stylesheet (see scripts/tailwind.py); static/ holds committed images.
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR, check_dir=False), name="assets")
    app.mount("/static", StaticFiles(directory=APP_DIR / "static", check_dir=False), name="static")
    install_error_handlers(app)
    app.add_middleware(ResponseHeaders)
    return app
