"""Workitem detail endpoint (``GET /api/workitems/{id}``)."""

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from .schemas import Dispatch, WorkitemDetail
from .state import Repository, get_repository

router = APIRouter(tags=["workitems"])

# The contract caps ``limit`` at 500 for the dispatch list; the detail view
# embeds dispatches, so it reuses the same ceiling.
DETAIL_DISPATCH_LIMIT = 500


@router.get(
    "/workitems/{id}",
    response_model=WorkitemDetail,
    responses={404: {"description": "工单不存在"}},
)
def get_workitem(
    id: str, repo: Repository = Depends(get_repository)
) -> WorkitemDetail | JSONResponse:
    workitem = repo.get_workitem(id)
    if workitem is None:
        return JSONResponse(
            status_code=404,
            content={"error": "not_found", "detail": f"Workitem {id!r} not found"},
        )

    dispatches, _ = repo.list_dispatches(workitem_id=id, limit=DETAIL_DISPATCH_LIMIT)
    payload = dict(workitem)
    payload.setdefault("description", "")
    payload["dispatches"] = [Dispatch.model_validate(item) for item in dispatches]
    return WorkitemDetail.model_validate(payload)
