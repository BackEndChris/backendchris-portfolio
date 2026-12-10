from fastapi import APIRouter, Request, Response, status

from app.db import database_is_ready

router = APIRouter(tags=["health"])


@router.api_route("/health", methods=["GET", "HEAD"])
def health() -> dict[str, str]:
    """Liveness: the process is up. Never touches the database."""
    return {"status": "ok"}


@router.api_route("/ready", methods=["GET", "HEAD"])
def ready(request: Request, response: Response) -> dict[str, str]:
    """Readiness: the database is reachable and its schema can serve this version."""
    if database_is_ready(request.app.state.engine):
        return {"status": "ready"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "unavailable"}
