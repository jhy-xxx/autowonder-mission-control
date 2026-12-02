"""SSE stream endpoint (``GET /api/events/stream``)."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from ..events import event_bus
from .overview import build_overview
from .state import Repository, get_repository

router = APIRouter(tags=["events"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _parse_last_event_id(request: Request) -> int | None:
    """Read the replay cursor from the header or the query fallback."""
    raw = request.headers.get("last-event-id")
    if raw is None:
        raw = request.query_params.get("lastEventId")
    if raw is None:
        return None
    try:
        value = int(raw.strip())
    except ValueError:
        return None
    return value if value >= 0 else None


@router.get("/events/stream")
async def stream_events(
    request: Request, repo: Repository = Depends(get_repository)
) -> StreamingResponse:
    last_event_id = _parse_last_event_id(request)
    snapshot = build_overview(repo).model_dump(mode="json")
    frames = event_bus.stream(
        last_event_id=last_event_id, initial=("snapshot", snapshot)
    )
    return StreamingResponse(
        frames, media_type="text/event-stream", headers=SSE_HEADERS
    )
