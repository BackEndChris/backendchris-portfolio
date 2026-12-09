from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings, get_settings
from app.db import create_db_engine
from app.routers import health


def create_app(settings: Settings | None = None) -> FastAPI:
    """App factory. Run with: uvicorn --factory app.main:create_app"""
    settings = settings or get_settings()
    # Creating an engine does not connect, so the app starts (and /health works) even if the DB is down.
    engine = create_db_engine(settings.database_url, settings.db_connect_timeout_seconds)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        engine.dispose()

    # No public API docs on the portfolio itself; it is a server-rendered site.
    app = FastAPI(
        title="backendchris-portfolio", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    app.state.settings = settings
    app.state.engine = engine
    app.include_router(health.router)
    return app
