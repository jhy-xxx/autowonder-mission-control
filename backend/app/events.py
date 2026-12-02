"""Server-Sent Events hub for Mission Control.

The hub keeps a bounded replay buffer so an ``EventSource`` reconnect that
sends ``Last-Event-ID`` can recover the events it missed. Emitters (the
poller or request handlers) call :func:`publish`; subscribers consume
:meth:`EventBus.stream` through the ``/api/events/stream`` route.
"""

from __future__ import annotations

import asyncio
import json
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock
from typing import Any, AsyncIterator

HEARTBEAT_INTERVAL_SECONDS = 15.0
HISTORY_SIZE = 500
SUBSCRIBER_QUEUE_SIZE = 1024

# Event types required by W2, plus the initial snapshot frame used by the
# dashboard to render before the first incremental event arrives.
SSE_EVENT_TYPES = frozenset(
    {
        "dispatch.updated",
        "workitem.updated",
        "executor.status",
        "alert",
        "snapshot.stale",
        "heartbeat",
        "snapshot",
    }
)


def utc_now_iso() -> str:
    """Return the current UTC time as an RFC 3339 timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class SseEvent:
    id: int
    type: str
    data: dict[str, Any]


def format_sse_frame(event: SseEvent) -> str:
    """Encode one event using the standard ``id``/``event``/``data`` frame."""
    payload = json.dumps(event.data, ensure_ascii=False, separators=(",", ":"))
    return f"id: {event.id}\nevent: {event.type}\ndata: {payload}\n\n"


class EventBus:
    """Fan-out hub with a replay window for ``Last-Event-ID`` reconnects."""

    def __init__(
        self,
        *,
        history_size: int = HISTORY_SIZE,
        heartbeat_interval: float = HEARTBEAT_INTERVAL_SECONDS,
        queue_size: int = SUBSCRIBER_QUEUE_SIZE,
    ) -> None:
        self._history: deque[SseEvent] = deque(maxlen=history_size)
        self._subscribers: dict[asyncio.Queue[SseEvent], asyncio.AbstractEventLoop] = {}
        self._heartbeat_interval = heartbeat_interval
        self._queue_size = queue_size
        self._next_id = 1
        self._lock = Lock()

    @property
    def last_event_id(self) -> int:
        with self._lock:
            return self._next_id - 1

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def publish(self, event_type: str, data: dict[str, Any]) -> SseEvent:
        """Record an event in the replay buffer and broadcast it.

        Safe to call from request threads as well as the event loop; each
        subscriber is handed the event on its own loop.
        """
        if event_type not in SSE_EVENT_TYPES:
            raise ValueError(f"unsupported SSE event type: {event_type}")
        with self._lock:
            event = self._allocate_locked(event_type, data)
            self._history.append(event)
            subscribers = list(self._subscribers.items())
        for queue, loop in subscribers:
            try:
                loop.call_soon_threadsafe(self._deliver, queue, event)
            except RuntimeError:
                # The subscriber loop has already closed; drop it lazily.
                continue
        return event

    async def stream(
        self,
        *,
        last_event_id: int | None = None,
        initial: tuple[str, dict[str, Any]] | None = None,
    ) -> AsyncIterator[str]:
        """Yield SSE frames: replayed history, an optional snapshot, then live."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[SseEvent] = asyncio.Queue(maxsize=self._queue_size)
        with self._lock:
            self._subscribers[queue] = loop
            # Allocate the snapshot before any live event can be queued so the
            # emitted ids stay monotonic: replay (< snapshot) then live events.
            snapshot = self._allocate_locked(*initial) if initial is not None else None
            replay = (
                [event for event in self._history if event.id > last_event_id]
                if last_event_id is not None
                else []
            )
        try:
            for event in replay:
                yield format_sse_frame(event)

            if snapshot is not None:
                yield format_sse_frame(snapshot)

            while True:
                try:
                    event = await asyncio.wait_for(
                        queue.get(), timeout=self._heartbeat_interval
                    )
                except asyncio.TimeoutError:
                    with self._lock:
                        heartbeat = self._allocate_locked(
                            "heartbeat", {"ts": utc_now_iso()}
                        )
                    yield format_sse_frame(heartbeat)
                    continue
                yield format_sse_frame(event)
        finally:
            with self._lock:
                self._subscribers.pop(queue, None)

    def _allocate_locked(self, event_type: str, data: dict[str, Any]) -> SseEvent:
        event = SseEvent(id=self._next_id, type=event_type, data=data)
        self._next_id += 1
        return event

    def _deliver(self, queue: asyncio.Queue[SseEvent], event: SseEvent) -> None:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            # Prefer dropping the oldest buffered event over stalling emitters.
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            queue.put_nowait(event)


event_bus = EventBus()
