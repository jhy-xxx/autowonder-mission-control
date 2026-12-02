"""Dispatch list endpoint (``GET /api/dispatches``)."""

from fastapi import APIRouter, Depends, Query

from .schemas import Dispatch, DispatchList
from .state import Repository, get_repository

router = APIRouter(tags=["dispatches"])


@router.get("/dispatches", response_model=DispatchList)
def list_dispatches(
    status: str | None = None,
    workitem_id: str | None = Query(default=None, alias="workitemId"),
    limit: int = Query(default=50, ge=1, le=500),
    repo: Repository = Depends(get_repository),
) -> DispatchList:
    items, total = repo.list_dispatches(
        status=status, workitem_id=workitem_id, limit=limit
    )
    return DispatchList(
        items=[Dispatch.model_validate(item) for item in items], total=total
    )
