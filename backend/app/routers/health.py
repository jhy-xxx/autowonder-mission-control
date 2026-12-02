"""Health endpoint (``GET /api/health``)."""

from fastapi import APIRouter, Depends, Request

from .schemas import HealthResponse
from .state import Repository, get_repository

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def get_health(
    request: Request, repo: Repository = Depends(get_repository)
) -> HealthResponse:
    reachable, _ = repo.platform_status()
    return HealthResponse(
        status="ok" if reachable else "degraded",
        version=request.app.version,
    )
