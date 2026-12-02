"""Asyncio poller running two cadences against the AutoWonder platform.

Dispatches change quickly and are polled every two seconds; executors, agents
and workitems change slowly and are polled every ten seconds. Each successful
poll writes a snapshot through :class:`~app.store.SnapshotStore`, which turns
new or changed rows into deduplicated events.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from collections.abc import Awaitable, Callable, Iterable
from typing import Any

from .aw_client import AwClient, AwClientError
from .store import SnapshotStore, StoredEvent

logger = logging.getLogger(__name__)

EventCallback = Callable[[StoredEvent], Awaitable[None] | None]
Fetcher = Callable[[], Awaitable[Iterable[Any]]]


class Poller:
    """Dual-cadence async poller."""

    def __init__(
        self,
        client: AwClient,
        store: SnapshotStore,
        *,
        dispatch_interval: float = 2.0,
        resource_interval: float = 10.0,
        on_event: EventCallback | None = None,
    ) -> None:
        if dispatch_interval <= 0 or resource_interval <= 0:
            raise ValueError("polling intervals must be greater than zero")
        self._client = client
        self._store = store
        self._dispatch_interval = dispatch_interval
        self._resource_interval = resource_interval
        self._on_event = on_event
        self._stop_event = asyncio.Event()
        self._tasks: list[asyncio.Task[None]] = []
        self._last_errors: dict[str, str] = {}

    @property
    def dispatch_interval(self) -> float:
        return self._dispatch_interval

    @property
    def resource_interval(self) -> float:
        return self._resource_interval

    @property
    def last_errors(self) -> dict[str, str]:
        return dict(self._last_errors)

    async def poll_dispatches(self) -> list[StoredEvent]:
        items = await self._client.list_dispatches()
        self._last_errors.pop("dispatches", None)
        return await self._emit("dispatches", items)

    async def poll_resources(self) -> list[StoredEvent]:
        emitted: list[StoredEvent] = []
        for entity, fetch in self._resource_sources():
            try:
                items = await fetch()
            except AwClientError as exc:
                self._record_error(entity, exc)
                continue
            self._last_errors.pop(entity, None)
            emitted.extend(await self._emit(entity, items))
        return emitted

    async def run_once(self) -> list[StoredEvent]:
        """Run one pass of both cadences; useful for startup and tests."""
        events = await self.poll_dispatches()
        events.extend(await self.poll_resources())
        return events

    async def run(self) -> None:
        self._stop_event.clear()
        self._tasks = [
            asyncio.create_task(
                self._loop("dispatches", self.poll_dispatches, self._dispatch_interval)
            ),
            asyncio.create_task(
                self._loop("resources", self.poll_resources, self._resource_interval)
            ),
        ]
        try:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        finally:
            self._tasks = []

    async def stop(self) -> None:
        self._stop_event.set()
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _loop(
        self, label: str, step: Callable[[], Awaitable[Any]], interval: float
    ) -> None:
        loop = asyncio.get_running_loop()
        while not self._stop_event.is_set():
            started = loop.time()
            try:
                await step()
            except AwClientError as exc:
                self._record_error(label, exc)
            except Exception as exc:  # noqa: BLE001 - polling must survive bad payloads
                self._record_error(label, exc)
            elapsed = loop.time() - started
            delay = max(0.0, interval - elapsed)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
            except TimeoutError:
                continue

    async def _emit(self, entity: str, items: Iterable[Any]) -> list[StoredEvent]:
        events = self._store.apply_snapshot(entity, items)
        for event in events:
            if self._on_event is None:
                continue
            result = self._on_event(event)
            if inspect.isawaitable(result):
                await result
        return events

    def _resource_sources(self) -> tuple[tuple[str, Fetcher], ...]:
        return (
            ("executors", self._client.list_executors),
            ("agents", self._client.list_agents),
            ("workitems", self._client.list_workitems),
        )

    def _record_error(self, label: str, exc: BaseException) -> None:
        name = type(exc).__name__
        self._last_errors[label] = name
        logger.warning("polling %s failed: %s", label, name)
