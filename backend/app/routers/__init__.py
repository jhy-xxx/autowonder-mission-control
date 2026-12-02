"""HTTP routers for the Mission Control API."""

from fastapi import APIRouter

from . import dispatches, events, health, overview, workitems

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(overview.router)
api_router.include_router(workitems.router)
api_router.include_router(dispatches.router)
api_router.include_router(events.router)

__all__ = ["api_router"]
