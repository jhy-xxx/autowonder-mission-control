"""Response models mirroring ``contracts/openapi.yaml``.

The contract is the single source of truth for the HTTP surface, so every
model here keeps the same field names and optionality as the spec.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

ExecutorStatus = Literal["online", "busy", "offline", "unknown"]
AgentStatus = Literal["idle", "working", "blocked", "offline"]
DispatchStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
HealthStatus = Literal["ok", "degraded"]


class HealthResponse(BaseModel):
    status: HealthStatus
    version: str


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None


class Platform(BaseModel):
    reachable: bool
    latencyMs: float


class Executor(BaseModel):
    id: str
    name: str
    status: ExecutorStatus
    currentWorkitemId: str | None = None
    lastHeartbeatAt: str | None = None


class Agent(BaseModel):
    id: str
    name: str
    roleCode: str
    status: AgentStatus
    activeWorkitemId: str | None = None


class WorkitemSummary(BaseModel):
    id: str
    title: str
    status: str
    assigneeId: str | None = None
    updatedAt: str


class Dispatch(BaseModel):
    id: str
    workitemId: str
    stepId: str
    stepName: str | None = None
    status: DispatchStatus
    createdAt: str
    finishedAt: str | None = None


class WorkitemDetail(WorkitemSummary):
    description: str = ""
    dispatches: list[Dispatch] = []


class DispatchList(BaseModel):
    items: list[Dispatch]
    total: int


class Kpis(BaseModel):
    activeWorkitems: int
    runningDispatches: int
    eventsPerMinute: float
    failureRate: float


class Overview(BaseModel):
    generatedAt: str
    platform: Platform
    executors: list[Executor]
    agents: list[Agent]
    workitems: list[WorkitemSummary]
    kpis: Kpis
