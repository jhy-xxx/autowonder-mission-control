"""Overview snapshot endpoint (``GET /api/overview``)."""

from fastapi import APIRouter, Depends

from ..events import utc_now_iso
from .schemas import Agent, Executor, Kpis, Overview, Platform, WorkitemSummary
from .state import Repository, get_repository

router = APIRouter(tags=["overview"])


def build_overview(repo: Repository) -> Overview:
    """Aggregate the repository into the contract's ``Overview`` payload."""
    reachable, latency_ms = repo.platform_status()
    return Overview(
        generatedAt=utc_now_iso(),
        platform=Platform(reachable=reachable, latencyMs=latency_ms),
        executors=[Executor.model_validate(item) for item in repo.list_executors()],
        agents=[Agent.model_validate(item) for item in repo.list_agents()],
        workitems=[
            WorkitemSummary.model_validate(item) for item in repo.list_workitems()
        ],
        kpis=Kpis.model_validate(repo.kpis()),
    )


@router.get("/overview", response_model=Overview)
def get_overview(repo: Repository = Depends(get_repository)) -> Overview:
    return build_overview(repo)
