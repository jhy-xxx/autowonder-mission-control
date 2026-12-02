"""Data access seam for the Mission Control routes.

W2 only owns the HTTP surface. The poller/store workitem later swaps in a
SQLite-backed implementation by calling :func:`set_repository`; until then
the in-memory repository serves an empty (or test-seeded) snapshot.
"""

from __future__ import annotations

from threading import Lock
from typing import Any, Protocol, runtime_checkable

TERMINAL_WORKITEM_STATUSES = frozenset({"done", "completed", "cancelled", "canceled"})
FAILED_DISPATCH_STATUSES = frozenset({"failed", "cancelled", "canceled"})


@runtime_checkable
class Repository(Protocol):
    """Read-only view of platform state consumed by the routers."""

    def platform_status(self) -> tuple[bool, float]:
        """Return ``(reachable, latency_ms)`` for the upstream platform."""

    def list_executors(self) -> list[dict[str, Any]]: ...

    def list_agents(self) -> list[dict[str, Any]]: ...

    def list_workitems(self) -> list[dict[str, Any]]: ...

    def get_workitem(self, workitem_id: str) -> dict[str, Any] | None: ...

    def list_dispatches(
        self,
        *,
        status: str | None = None,
        workitem_id: str | None = None,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        """Return ``(items, total)`` where ``total`` ignores ``limit``."""

    def kpis(self) -> dict[str, Any]: ...


class InMemoryRepository:
    """Simple in-process repository used until the store workitem lands."""

    def __init__(
        self,
        *,
        executors: list[dict[str, Any]] | None = None,
        agents: list[dict[str, Any]] | None = None,
        workitems: list[dict[str, Any]] | None = None,
        dispatches: list[dict[str, Any]] | None = None,
        platform_reachable: bool = True,
        platform_latency_ms: float = 0.0,
    ) -> None:
        self._lock = Lock()
        self._executors = list(executors or [])
        self._agents = list(agents or [])
        self._workitems = list(workitems or [])
        self._dispatches = list(dispatches or [])
        self._platform_reachable = platform_reachable
        self._platform_latency_ms = platform_latency_ms

    def replace_all(
        self,
        *,
        executors: list[dict[str, Any]] | None = None,
        agents: list[dict[str, Any]] | None = None,
        workitems: list[dict[str, Any]] | None = None,
        dispatches: list[dict[str, Any]] | None = None,
    ) -> None:
        with self._lock:
            if executors is not None:
                self._executors = list(executors)
            if agents is not None:
                self._agents = list(agents)
            if workitems is not None:
                self._workitems = list(workitems)
            if dispatches is not None:
                self._dispatches = list(dispatches)

    def set_platform_status(self, *, reachable: bool, latency_ms: float) -> None:
        with self._lock:
            self._platform_reachable = reachable
            self._platform_latency_ms = latency_ms

    def platform_status(self) -> tuple[bool, float]:
        with self._lock:
            return self._platform_reachable, self._platform_latency_ms

    def list_executors(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._executors)

    def list_agents(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._agents)

    def list_workitems(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._workitems)

    def get_workitem(self, workitem_id: str) -> dict[str, Any] | None:
        with self._lock:
            for item in self._workitems:
                if item.get("id") == workitem_id:
                    return dict(item)
        return None

    def list_dispatches(
        self,
        *,
        status: str | None = None,
        workitem_id: str | None = None,
        limit: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        with self._lock:
            matches = [
                dict(item)
                for item in self._dispatches
                if (status is None or item.get("status") == status)
                and (workitem_id is None or item.get("workitemId") == workitem_id)
            ]
        matches.sort(key=lambda item: item.get("createdAt", ""), reverse=True)
        return matches[:limit], len(matches)

    def kpis(self) -> dict[str, Any]:
        with self._lock:
            workitems = list(self._workitems)
            dispatches = list(self._dispatches)
        total = len(dispatches)
        failed = sum(1 for item in dispatches if item.get("status") in FAILED_DISPATCH_STATUSES)
        return {
            "activeWorkitems": sum(
                1 for item in workitems if item.get("status") not in TERMINAL_WORKITEM_STATUSES
            ),
            "runningDispatches": sum(
                1 for item in dispatches if item.get("status") == "running"
            ),
            "eventsPerMinute": 0.0,
            "failureRate": (failed / total) if total else 0.0,
        }


_repository: Repository = InMemoryRepository()


def get_repository() -> Repository:
    """FastAPI dependency returning the active repository."""
    return _repository


def set_repository(repository: Repository) -> None:
    """Swap the active repository (used by the store bootstrap or tests)."""
    global _repository
    _repository = repository
