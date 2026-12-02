"""HTTP client for the upstream AutoWonder platform.

The client handles login, token caching, transparent re-login on ``401`` and
workspace switching, then exposes the read endpoints the poller needs. Every
payload is normalised into the models declared in ``contracts/openapi.yaml``
so the rest of the backend never sees upstream field-name drift.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Self
from urllib.parse import quote

import httpx

LOGIN_PATH = "/api/auth/login"
EXECUTORS_PATH = "/api/executors"
AGENTS_PATH = "/api/agents"
WORKITEMS_PATH = "/api/workitems"
DISPATCHES_PATH = "/api/dispatches"
WORKSPACE_SWITCH_PATH = "/api/workspaces/{workspace_id}/switch"

_WORKSPACE_HEADER = "X-Workspace-Id"


class AwClientError(RuntimeError):
    """Base error for failures talking to the AutoWonder platform."""


class AwAuthError(AwClientError):
    """Raised when authentication fails or the platform returns no token."""


# Status vocabularies from contracts/openapi.yaml, plus tolerated upstream aliases.
_EXECUTOR_STATUS = {
    "online": "online",
    "available": "online",
    "idle": "online",
    "ready": "online",
    "busy": "busy",
    "working": "busy",
    "in_use": "busy",
    "running": "busy",
    "offline": "offline",
    "disconnected": "offline",
    "down": "offline",
    "unavailable": "offline",
    "unknown": "unknown",
}

_AGENT_STATUS = {
    "idle": "idle",
    "available": "idle",
    "online": "idle",
    "ready": "idle",
    "working": "working",
    "busy": "working",
    "running": "working",
    "active": "working",
    "blocked": "blocked",
    "waiting": "blocked",
    "stuck": "blocked",
    "error": "blocked",
    "failed": "blocked",
    "offline": "offline",
    "disconnected": "offline",
    "down": "offline",
    "inactive": "offline",
}

_DISPATCH_STATUS = {
    "queued": "queued",
    "pending": "queued",
    "scheduled": "queued",
    "created": "queued",
    "running": "running",
    "in_progress": "running",
    "active": "running",
    "executing": "running",
    "succeeded": "succeeded",
    "success": "succeeded",
    "completed": "succeeded",
    "done": "succeeded",
    "finished": "succeeded",
    "failed": "failed",
    "error": "failed",
    "errored": "failed",
    "failure": "failed",
    "cancelled": "cancelled",
    "canceled": "cancelled",
    "aborted": "cancelled",
    "stopped": "cancelled",
}


def _pick(payload: Mapping[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in payload and payload[key] is not None:
            return payload[key]
    return None


def _text(payload: Mapping[str, Any], *keys: str) -> str | None:
    value = _pick(payload, *keys)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _entity_id(payload: Mapping[str, Any]) -> str:
    value = _text(payload, "id", "uuid", "_id")
    if value is None:
        raise ValueError("payload is missing an id")
    return value


def _normalize_status(
    payload: Mapping[str, Any],
    aliases: Mapping[str, str],
    default: str,
) -> str:
    raw = _text(payload, "status", "state")
    if raw is None:
        return default
    key = raw.lower().replace("-", "_").replace(" ", "_")
    return aliases.get(key, default)


@dataclass(frozen=True, slots=True)
class Executor:
    id: str
    name: str
    status: str = "unknown"
    current_workitem_id: str | None = None
    last_heartbeat_at: str | None = None

    @property
    def entity_id(self) -> str:
        return self.id

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> Executor:
        executor_id = _entity_id(payload)
        return cls(
            id=executor_id,
            name=_text(payload, "name", "displayName", "display_name") or executor_id,
            status=_normalize_status(payload, _EXECUTOR_STATUS, "unknown"),
            current_workitem_id=_text(
                payload, "currentWorkitemId", "current_workitem_id"
            ),
            last_heartbeat_at=_text(
                payload, "lastHeartbeatAt", "last_heartbeat_at", "heartbeatAt"
            ),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "currentWorkitemId": self.current_workitem_id,
            "lastHeartbeatAt": self.last_heartbeat_at,
        }


@dataclass(frozen=True, slots=True)
class Agent:
    id: str
    name: str
    role_code: str
    status: str = "offline"
    active_workitem_id: str | None = None

    @property
    def entity_id(self) -> str:
        return self.id

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> Agent:
        agent_id = _entity_id(payload)
        return cls(
            id=agent_id,
            name=_text(payload, "name", "displayName", "display_name") or agent_id,
            role_code=_text(payload, "roleCode", "role_code", "role") or "",
            status=_normalize_status(payload, _AGENT_STATUS, "offline"),
            active_workitem_id=_text(
                payload, "activeWorkitemId", "active_workitem_id"
            ),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "roleCode": self.role_code,
            "status": self.status,
            "activeWorkitemId": self.active_workitem_id,
        }


@dataclass(frozen=True, slots=True)
class Workitem:
    id: str
    title: str
    status: str
    updated_at: str
    assignee_id: str | None = None

    @property
    def entity_id(self) -> str:
        return self.id

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> Workitem:
        workitem_id = _entity_id(payload)
        return cls(
            id=workitem_id,
            title=_text(payload, "title", "name") or workitem_id,
            status=_text(payload, "status", "state", "statusName", "statusLabelKey", "statusCategory") or "",
            updated_at=_text(
                payload, "updatedAt", "updated_at", "gmtModified", "modifiedAt", "gmtCreate", "createdAt"
            )
            or "",
            assignee_id=_text(payload, "assigneeId", "assignee_id"),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status,
            "assigneeId": self.assignee_id,
            "updatedAt": self.updated_at,
        }


@dataclass(frozen=True, slots=True)
class Dispatch:
    id: str
    workitem_id: str
    step_id: str
    status: str
    created_at: str
    step_name: str | None = None
    finished_at: str | None = None

    @property
    def entity_id(self) -> str:
        return self.id

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> Dispatch:
        return cls(
            id=_entity_id(payload),
            workitem_id=_text(payload, "workitemId", "workitem_id") or "",
            step_id=_text(payload, "stepId", "step_id") or "",
            status=_normalize_status(payload, _DISPATCH_STATUS, "queued"),
            created_at=_text(payload, "createdAt", "created_at", "gmtCreate", "gmtModified") or "",
            step_name=_text(payload, "stepName", "step_name"),
            finished_at=_text(payload, "finishedAt", "finished_at"),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "workitemId": self.workitem_id,
            "stepId": self.step_id,
            "stepName": self.step_name,
            "status": self.status,
            "createdAt": self.created_at,
            "finishedAt": self.finished_at,
        }


def _extract_items(payload: Any) -> list[Mapping[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, Mapping)]
    if isinstance(payload, Mapping):
        for key in ("items", "results", "data", "list", "records"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, Mapping)]
            if isinstance(value, Mapping):
                nested = _extract_items(value)
                if nested:
                    return nested
    return []


def _extract_token(payload: Any) -> str | None:
    if isinstance(payload, str):
        return payload.strip() or None
    if isinstance(payload, Mapping):
        for key in ("token", "accessToken", "access_token", "authToken", "auth_token"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        for key in ("data", "result", "auth"):
            nested = _extract_token(payload.get(key))
            if nested:
                return nested
    return None


class AwClient:
    """Async client for the AutoWonder platform read API."""

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        *,
        workspace_id: str | None = None,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._username = username
        self._password = password
        self._workspace_id = workspace_id
        self._timeout = timeout
        self._client = client
        self._owns_client = client is None
        self._token: str | None = None
        self._login_lock = asyncio.Lock()

    async def __aenter__(self) -> Self:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    @property
    def token(self) -> str | None:
        return self._token

    @property
    def workspace_id(self) -> str | None:
        return self._workspace_id

    async def login(self) -> str:
        """Authenticate and cache the access token."""
        async with self._login_lock:
            return await self._login_locked()

    async def _login_locked(self) -> str:
        client = self._ensure_http_client()
        response = await self._send(
            client,
            "POST",
            LOGIN_PATH,
            json={"username": self._username, "password": self._password},
            authenticated=False,
        )
        if response.status_code in (401, 403):
            raise AwAuthError("platform rejected the credentials")
        if response.status_code >= 400:
            raise AwClientError(
                f"login failed with status {response.status_code}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise AwAuthError("login response is not valid JSON") from exc
        token = _extract_token(payload)
        if token is None:
            raise AwAuthError("login response did not contain a token")
        self._token = token
        return token

    async def switch_workspace(self, workspace_id: str) -> None:
        """Switch the active workspace and keep it on later requests."""
        previous = self._workspace_id
        self._workspace_id = workspace_id
        try:
            await self._ensure_token()
            payload = await self._request(
                "POST",
                WORKSPACE_SWITCH_PATH.format(
                    workspace_id=quote(workspace_id, safe="")
                ),
            )
            token = _extract_token(payload)
            if token:
                self._token = token
        except Exception:
            self._workspace_id = previous
            raise

    async def list_executors(self) -> list[Executor]:
        return await self._list(EXECUTORS_PATH, Executor)

    async def list_agents(self) -> list[Agent]:
        return await self._list(AGENTS_PATH, Agent)

    async def list_workitems(self) -> list[Workitem]:
        return await self._list(WORKITEMS_PATH, Workitem)

    async def list_dispatches(self) -> list[Dispatch]:
        return await self._list(DISPATCHES_PATH, Dispatch)

    async def _list(self, path: str, model: type[Any]) -> list[Any]:
        payload = await self._request("GET", path)
        items: list[Any] = []
        for raw in _extract_items(payload):
            try:
                items.append(model.from_payload(raw))
            except (TypeError, ValueError) as exc:
                raise AwClientError(
                    f"{path} returned an item that could not be parsed"
                ) from exc
        return items

    async def _ensure_token(self) -> None:
        if self._token is not None:
            return
        async with self._login_lock:
            if self._token is None:
                await self._login_locked()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Mapping[str, Any] | None = None,
    ) -> Any:
        await self._ensure_token()
        response = await self._send(
            self._ensure_http_client(),
            method,
            path,
            json=json,
            params=params,
        )
        if response.status_code == 401:
            self._token = None
            await self._ensure_token()
            response = await self._send(
                self._ensure_http_client(),
                method,
                path,
                json=json,
                params=params,
            )
        if response.status_code >= 400:
            raise AwClientError(
                f"{method} {path} failed with status {response.status_code}"
            )
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise AwClientError(f"{method} {path} returned invalid JSON") from exc

    async def _send(
        self,
        client: httpx.AsyncClient,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Mapping[str, Any] | None = None,
        authenticated: bool = True,
    ) -> httpx.Response:
        headers = {"Accept": "application/json"}
        if authenticated:
            if self._token:
                headers["Authorization"] = f"Bearer {self._token}"
            if self._workspace_id:
                headers[_WORKSPACE_HEADER] = self._workspace_id
        try:
            return await client.request(
                method,
                f"{self._base_url}{path}",
                headers=headers,
                json=json,
                params=params,
            )
        except httpx.HTTPError as exc:
            raise AwClientError(
                f"{method} {path} request failed: {type(exc).__name__}"
            ) from exc

    def _ensure_http_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client
