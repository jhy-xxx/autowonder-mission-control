"""Poller cadence, event emission, deduplication and fault tolerance."""

import asyncio
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from app.aw_client import Agent, AwClientError, Dispatch, Executor, Workitem
from app.poller import Poller
from app.store import SnapshotStore, StoredEvent


class FakeClient:
    def __init__(self) -> None:
        self.executors = [
            Executor(id="e1", name="Ex", status="online", current_workitem_id="w1")
        ]
        self.agents = [
            Agent(id="a1", name="Ag", role_code="MC_BE_DATA", status="working")
        ]
        self.workitems = [
            Workitem(
                id="w1",
                title="W1",
                status="doing",
                updated_at="2026-01-01T00:00:00Z",
            )
        ]
        self.dispatches = [
            Dispatch(
                id="d1",
                workitem_id="w1",
                step_id="10004",
                status="running",
                created_at="2026-01-01T00:00:00Z",
                step_name="Develop",
            )
        ]
        self.failures: dict[str, Exception] = {}
        self.calls: Counter[str] = Counter()

    async def _call(self, name: str) -> None:
        self.calls[name] += 1
        failure = self.failures.get(name)
        if failure is not None:
            raise failure

    async def list_executors(self) -> list[Executor]:
        await self._call("executors")
        return list(self.executors)

    async def list_agents(self) -> list[Agent]:
        await self._call("agents")
        return list(self.agents)

    async def list_workitems(self) -> list[Workitem]:
        await self._call("workitems")
        return list(self.workitems)

    async def list_dispatches(self) -> list[Dispatch]:
        await self._call("dispatches")
        return list(self.dispatches)


def make_poller(
    tmp_path: Path, client: FakeClient | None = None, **kwargs: Any
) -> tuple[Poller, FakeClient, SnapshotStore]:
    store = SnapshotStore(tmp_path / "poller.db")
    fake = client or FakeClient()
    return Poller(fake, store, **kwargs), fake, store


def test_default_cadences_are_two_and_ten_seconds(tmp_path: Path) -> None:
    poller, _, _ = make_poller(tmp_path)

    assert poller.dispatch_interval == 2.0
    assert poller.resource_interval == 10.0


def test_invalid_intervals_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        make_poller(tmp_path, dispatch_interval=0)


def test_run_once_emits_created_events_for_every_entity(tmp_path: Path) -> None:
    poller, client, _ = make_poller(tmp_path)

    events = asyncio.run(poller.run_once())

    assert {event.entity for event in events} == {
        "dispatches",
        "executors",
        "agents",
        "workitems",
    }
    assert all(event.event_type == "created" for event in events)
    assert client.calls["dispatches"] == 1
    assert client.calls["executors"] == 1


def test_second_poll_is_deduplicated(tmp_path: Path) -> None:
    poller, _, store = make_poller(tmp_path)

    asyncio.run(poller.run_once())
    second = asyncio.run(poller.run_once())

    assert second == []
    assert store.count_events() == 4


def test_changed_status_produces_events_on_next_poll(tmp_path: Path) -> None:
    poller, client, _ = make_poller(tmp_path)

    asyncio.run(poller.run_once())
    client.dispatches = [
        Dispatch(
            id="d1",
            workitem_id="w1",
            step_id="10004",
            status="succeeded",
            created_at="2026-01-01T00:00:00Z",
            step_name="Develop",
        )
    ]

    events = asyncio.run(poller.run_once())

    assert [(event.entity, event.event_type) for event in events] == [
        ("dispatches", "status_changed")
    ]


def test_callback_receives_each_emitted_event(tmp_path: Path) -> None:
    received: list[StoredEvent] = []

    async def on_event(event: StoredEvent) -> None:
        received.append(event)

    poller, _, _ = make_poller(tmp_path, on_event=on_event)

    events = asyncio.run(poller.run_once())

    assert len(received) == len(events) == 4
    assert {event.entity for event in received} == {
        "dispatches",
        "executors",
        "agents",
        "workitems",
    }


def test_failed_entity_does_not_block_other_entities(tmp_path: Path) -> None:
    poller, client, _ = make_poller(tmp_path)
    client.failures["agents"] = AwClientError("agents endpoint down")

    events = asyncio.run(poller.run_once())

    assert {event.entity for event in events} == {
        "dispatches",
        "executors",
        "workitems",
    }
    assert poller.last_errors == {"agents": "AwClientError"}


def test_error_is_cleared_after_recovery(tmp_path: Path) -> None:
    poller, client, _ = make_poller(tmp_path)
    client.failures["executors"] = AwClientError("temporary")

    asyncio.run(poller.run_once())
    assert "executors" in poller.last_errors

    client.failures.pop("executors")
    asyncio.run(poller.run_once())

    assert "executors" not in poller.last_errors


def test_run_loop_polls_until_stopped(tmp_path: Path) -> None:
    poller, client, _ = make_poller(
        tmp_path, dispatch_interval=0.01, resource_interval=0.01
    )

    async def scenario() -> None:
        task = asyncio.create_task(poller.run())
        await asyncio.sleep(0.05)
        await poller.stop()
        await asyncio.wait_for(task, timeout=1.0)

    asyncio.run(scenario())

    assert client.calls["dispatches"] >= 1
    assert client.calls["executors"] >= 1
