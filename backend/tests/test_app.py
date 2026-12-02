"""Backend tests: contract parity, REST status codes and SSE framing."""

import asyncio
import json
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.events import EventBus, SseEvent, format_sse_frame
from app.main import app
from app.routers.state import InMemoryRepository, get_repository

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"
EXPECTED_PATHS = {"/health", "/overview", "/workitems/{id}", "/dispatches", "/events/stream"}

client = TestClient(app)

EXECUTORS = [
    {
        "id": "EX-1",
        "name": "runner-1",
        "status": "online",
        "currentWorkitemId": "WI-1",
        "lastHeartbeatAt": "2026-01-03T00:00:00Z",
    }
]

AGENTS = [
    {
        "id": "AG-1",
        "name": "后端 API 与 SSE 工程师",
        "roleCode": "MC_BE_API",
        "status": "working",
        "activeWorkitemId": "WI-1",
    }
]

WORKITEMS = [
    {
        "id": "WI-1",
        "title": "实时大屏",
        "status": "doing",
        "assigneeId": "10003",
        "updatedAt": "2026-01-01T00:00:00Z",
        "description": "W2 后端 API 与 SSE",
    },
    {
        "id": "WI-2",
        "title": "契约骨架",
        "status": "done",
        "assigneeId": None,
        "updatedAt": "2026-01-02T00:00:00Z",
    },
]

DISPATCHES = [
    {
        "id": "D-1",
        "workitemId": "WI-1",
        "stepId": "10004",
        "stepName": "开发与自测",
        "status": "running",
        "createdAt": "2026-01-03T00:00:00Z",
        "finishedAt": None,
    },
    {
        "id": "D-2",
        "workitemId": "WI-1",
        "stepId": "10005",
        "stepName": "测试",
        "status": "failed",
        "createdAt": "2026-01-02T00:00:00Z",
        "finishedAt": "2026-01-02T01:00:00Z",
    },
    {
        "id": "D-3",
        "workitemId": "WI-2",
        "stepId": "10004",
        "stepName": "开发与自测",
        "status": "succeeded",
        "createdAt": "2026-01-01T00:00:00Z",
        "finishedAt": "2026-01-01T01:00:00Z",
    },
]


@pytest.fixture(autouse=True)
def repository():
    repo = InMemoryRepository(
        executors=EXECUTORS,
        agents=AGENTS,
        workitems=WORKITEMS,
        dispatches=DISPATCHES,
    )
    app.dependency_overrides[get_repository] = lambda: repo
    yield repo
    app.dependency_overrides.clear()


def load_contract() -> dict:
    with CONTRACT.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def test_health_returns_ok() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert isinstance(body["version"], str)


def test_health_reports_degraded_when_platform_unreachable(repository) -> None:
    repository.set_platform_status(reachable=False, latency_ms=120.0)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"


def test_contract_is_valid_yaml_with_expected_paths() -> None:
    contract = load_contract()
    assert contract["openapi"].startswith("3.")
    assert set(contract["paths"]) == EXPECTED_PATHS
    assert contract["paths"]["/events/stream"]["get"]["responses"]["200"]["content"]


def test_overview_schema_declares_required_sections() -> None:
    schema = load_contract()["components"]["schemas"]["Overview"]
    assert set(schema["required"]) == {
        "generatedAt",
        "platform",
        "executors",
        "agents",
        "workitems",
        "kpis",
    }
    platform = load_contract()["components"]["schemas"]["Platform"]
    assert set(platform["required"]) == {"reachable", "latencyMs"}


def test_overview_returns_required_sections() -> None:
    response = client.get("/api/overview")
    assert response.status_code == 200
    body = response.json()
    assert set(body) >= {
        "generatedAt",
        "platform",
        "executors",
        "agents",
        "workitems",
        "kpis",
    }
    assert body["platform"]["reachable"] is True
    assert [item["id"] for item in body["workitems"]] == ["WI-1", "WI-2"]
    assert body["kpis"]["activeWorkitems"] == 1
    assert body["kpis"]["runningDispatches"] == 1
    assert body["kpis"]["failureRate"] == pytest.approx(1 / 3)


def test_workitem_detail_returns_200() -> None:
    response = client.get("/api/workitems/WI-1")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == "WI-1"
    assert body["description"] == "W2 后端 API 与 SSE"
    assert {item["id"] for item in body["dispatches"]} == {"D-1", "D-2"}


def test_workitem_missing_returns_404() -> None:
    response = client.get("/api/workitems/missing")
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


def test_dispatches_support_status_workitem_and_limit_filters() -> None:
    everything = client.get("/api/dispatches")
    assert everything.status_code == 200
    assert everything.json()["total"] == 3
    assert [item["id"] for item in everything.json()["items"]] == ["D-1", "D-2", "D-3"]

    by_status = client.get("/api/dispatches", params={"status": "running"})
    assert by_status.json()["total"] == 1
    assert by_status.json()["items"][0]["id"] == "D-1"

    by_workitem = client.get("/api/dispatches", params={"workitemId": "WI-2"})
    assert by_workitem.json()["total"] == 1
    assert by_workitem.json()["items"][0]["id"] == "D-3"

    limited = client.get("/api/dispatches", params={"limit": 1})
    assert limited.json()["total"] == 3
    assert len(limited.json()["items"]) == 1


def test_dispatches_reject_out_of_range_limit() -> None:
    assert client.get("/api/dispatches", params={"limit": 0}).status_code == 422
    assert client.get("/api/dispatches", params={"limit": 501}).status_code == 422


def test_events_stream_returns_sse_snapshot_frame() -> None:
    with client.stream("GET", "/api/events/stream") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        assert response.headers["cache-control"] == "no-cache"

        lines: list[str] = []
        for line in response.iter_lines():
            if line == "":
                break
            lines.append(line)

    frame = "\n".join(lines)
    assert frame.startswith("id: ")
    assert "event: snapshot" in frame
    data_line = next(line for line in lines if line.startswith("data: "))
    payload = json.loads(data_line.removeprefix("data: "))
    assert "generatedAt" in payload
    assert "workitems" in payload


def test_events_stream_replays_after_last_event_id_header() -> None:
    from app.events import event_bus

    published = event_bus.publish("workitem.updated", {"id": "WI-9"})

    with client.stream(
        "GET",
        "/api/events/stream",
        headers={"Last-Event-ID": str(published.id - 1)},
    ) as response:
        assert response.status_code == 200
        lines: list[str] = []
        for line in response.iter_lines():
            if line == "":
                break
            lines.append(line)

    frame = "\n".join(lines)
    assert f"id: {published.id}" in frame
    assert "event: workitem.updated" in frame


def test_sse_frame_format() -> None:
    frame = format_sse_frame(
        SseEvent(id=7, type="alert", data={"level": "warning", "message": "重复派发"})
    )
    assert frame == (
        'id: 7\n'
        'event: alert\n'
        'data: {"level":"warning","message":"重复派发"}\n\n'
    )


async def _collect(bus: EventBus, *, last_event_id: int | None, count: int) -> list[str]:
    frames: list[str] = []
    stream = bus.stream(last_event_id=last_event_id)
    try:
        while len(frames) < count:
            frames.append(await stream.__anext__())
    finally:
        await stream.aclose()
    return frames


def test_event_bus_replays_events_after_last_event_id() -> None:
    bus = EventBus()
    first = bus.publish("workitem.updated", {"id": "WI-1"})
    second = bus.publish("dispatch.updated", {"id": "D-1"})

    frames = asyncio.run(_collect(bus, last_event_id=first.id, count=1))

    assert len(frames) == 1
    assert f"id: {second.id}" in frames[0]
    assert "event: dispatch.updated" in frames[0]


def test_event_bus_emits_heartbeat_when_idle() -> None:
    async def first_frame() -> str:
        bus = EventBus(heartbeat_interval=0.01)
        stream = bus.stream()
        try:
            return await stream.__anext__()
        finally:
            await stream.aclose()

    frame = asyncio.run(first_frame())
    assert "event: heartbeat" in frame
    assert '"ts"' in frame


def test_event_bus_rejects_unknown_event_type() -> None:
    bus = EventBus()
    with pytest.raises(ValueError):
        bus.publish("unknown.event", {})


def test_spa_static_files_fall_back_to_index(tmp_path) -> None:
    from fastapi import FastAPI

    from app.main import SPAStaticFiles

    (tmp_path / "index.html").write_text("<!doctype html><title>spa</title>", encoding="utf-8")
    probe = FastAPI()
    probe.mount("/", SPAStaticFiles(directory=tmp_path, html=True), name="frontend")

    with TestClient(probe) as probe_client:
        assert "spa" in probe_client.get("/").text
        assert "spa" in probe_client.get("/workitems/42").text
