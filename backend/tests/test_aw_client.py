"""AwClient behaviour exercised through ``httpx.MockTransport``."""

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

import httpx
import pytest
from app.aw_client import AwAuthError, AwClient, AwClientError

BASE = "https://platform.test"
T = TypeVar("T")


def run(coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro)


class Router:
    """Minimal URL router for ``httpx.MockTransport``."""

    def __init__(self) -> None:
        self._handlers: dict[
            tuple[str, str], Callable[[httpx.Request], httpx.Response]
        ] = {}
        self.requests: list[httpx.Request] = []

    def on(self, method: str, path: str, *responses: httpx.Response) -> "Router":
        if not responses:
            raise ValueError("at least one response is required")
        queue = list(responses)

        def handler(request: httpx.Request) -> httpx.Response:
            return queue.pop(0) if len(queue) > 1 else queue[0]

        self._handlers[(method.upper(), path)] = handler
        return self

    def calls(self, method: str, path: str) -> list[httpx.Request]:
        return [
            request
            for request in self.requests
            if request.method.upper() == method.upper()
            and request.url.path == path
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        handler = self._handlers.get((request.method.upper(), request.url.path))
        if handler is None:
            return httpx.Response(404, json={"error": "unexpected route"})
        return handler(request)


def test_login_is_cached_and_token_is_sent() -> None:
    router = Router()
    router.on(
        "POST", "/api/auth/login", httpx.Response(200, json={"token": "t1"})
    )
    router.on(
        "GET",
        "/api/executors",
        httpx.Response(
            200, json={"items": [{"id": "e1", "name": "Ex", "status": "online"}]}
        ),
    )

    async def scenario() -> list[Any]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(BASE, "operator", "test-password", client=http)
            first = await client.list_executors()
            second = await client.list_executors()
            assert client.token == "t1"
            return first + second

    results = run(scenario())

    assert [item.id for item in results] == ["e1", "e1"]
    assert len(router.calls("POST", "/api/auth/login")) == 1
    executor_calls = router.calls("GET", "/api/executors")
    assert len(executor_calls) == 2
    assert executor_calls[0].headers["authorization"] == "Bearer t1"


def test_401_triggers_relogin_and_retries_once() -> None:
    router = Router()
    router.on(
        "POST",
        "/api/auth/login",
        httpx.Response(200, json={"token": "stale"}),
        httpx.Response(200, json={"token": "fresh"}),
    )
    router.on(
        "GET",
        "/api/executors",
        httpx.Response(401),
        httpx.Response(200, json={"items": [{"id": "e1"}]}),
    )

    async def scenario() -> list[Any]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(BASE, "operator", "test-password", client=http)
            return await client.list_executors()

    assert len(run(scenario())) == 1

    assert len(router.calls("POST", "/api/auth/login")) == 2
    executor_calls = router.calls("GET", "/api/executors")
    assert len(executor_calls) == 2
    assert executor_calls[1].headers["authorization"] == "Bearer fresh"


def test_switch_workspace_updates_header_on_following_requests() -> None:
    router = Router()
    router.on(
        "POST", "/api/auth/login", httpx.Response(200, json={"token": "t1"})
    )
    router.on(
        "GET", "/api/executors", httpx.Response(200, json={"items": []})
    )
    router.on(
        "POST",
        "/api/workspaces/ws-2/switch",
        httpx.Response(200, json={"ok": True}),
    )

    async def scenario() -> str | None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(
                BASE, "operator", "test-password", workspace_id="ws-1", client=http
            )
            await client.list_executors()
            await client.switch_workspace("ws-2")
            await client.list_executors()
            return client.workspace_id

    assert run(scenario()) == "ws-2"

    switch_calls = router.calls("POST", "/api/workspaces/ws-2/switch")
    assert len(switch_calls) == 1
    assert switch_calls[0].headers["x-workspace-id"] == "ws-2"
    executor_calls = router.calls("GET", "/api/executors")
    assert executor_calls[0].headers["x-workspace-id"] == "ws-1"
    assert executor_calls[1].headers["x-workspace-id"] == "ws-2"


def test_switch_workspace_rolls_back_on_failure() -> None:
    router = Router()
    router.on(
        "POST", "/api/auth/login", httpx.Response(200, json={"token": "t1"})
    )
    router.on("POST", "/api/workspaces/ws-2/switch", httpx.Response(500))

    async def scenario() -> str | None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(
                BASE, "operator", "test-password", workspace_id="ws-1", client=http
            )
            with pytest.raises(AwClientError):
                await client.switch_workspace("ws-2")
            return client.workspace_id

    assert run(scenario()) == "ws-1"


def test_reads_normalise_upstream_payloads_to_contract_models() -> None:
    router = Router()
    router.on(
        "POST", "/api/auth/login", httpx.Response(200, json={"token": "t1"})
    )
    router.on(
        "GET",
        "/api/executors",
        httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "e1",
                        "name": "Executor One",
                        "status": "in_use",
                        "current_workitem_id": "w1",
                        "last_heartbeat_at": "2026-01-01T00:00:00Z",
                    }
                ]
            },
        ),
    )
    router.on(
        "GET",
        "/api/agents",
        httpx.Response(
            200,
            json={
                "data": {
                    "items": [
                        {
                            "uuid": "a1",
                            "displayName": "Agent One",
                            "role_code": "MC_BE_DATA",
                            "state": "working",
                            "activeWorkitemId": "w1",
                        }
                    ]
                }
            },
        ),
    )
    router.on(
        "GET",
        "/api/workitems",
        httpx.Response(
            200,
            json=[
                {
                    "id": "w1",
                    "title": "W1 work",
                    "status": "doing",
                    "assignee_id": "a1",
                    "updated_at": "2026-01-01T00:00:00Z",
                }
            ],
        ),
    )
    router.on(
        "GET",
        "/api/dispatches",
        httpx.Response(
            200,
            json={
                "results": [
                    {
                        "id": "d1",
                        "workitem_id": "w1",
                        "step_id": "10004",
                        "stepName": "Develop",
                        "status": "completed",
                        "created_at": "2026-01-01T00:00:00Z",
                        "finishedAt": None,
                    }
                ]
            },
        ),
    )

    async def scenario() -> tuple[Any, Any, Any, Any]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(BASE, "operator", "test-password", client=http)
            return (
                await client.list_executors(),
                await client.list_agents(),
                await client.list_workitems(),
                await client.list_dispatches(),
            )

    executors, agents, workitems, dispatches = run(scenario())

    assert executors[0].as_dict() == {
        "id": "e1",
        "name": "Executor One",
        "status": "busy",
        "currentWorkitemId": "w1",
        "lastHeartbeatAt": "2026-01-01T00:00:00Z",
    }
    assert agents[0].role_code == "MC_BE_DATA"
    assert agents[0].status == "working"
    assert agents[0].active_workitem_id == "w1"
    assert workitems[0].title == "W1 work"
    assert workitems[0].assignee_id == "a1"
    assert dispatches[0].status == "succeeded"
    assert dispatches[0].step_name == "Develop"
    assert dispatches[0].workitem_id == "w1"


def test_unknown_status_values_fall_back_to_safe_defaults() -> None:
    router = Router()
    router.on(
        "POST", "/api/auth/login", httpx.Response(200, json={"token": "t1"})
    )
    router.on(
        "GET",
        "/api/executors",
        httpx.Response(200, json={"items": [{"id": "e1", "status": "mystery"}]}),
    )
    router.on(
        "GET",
        "/api/agents",
        httpx.Response(200, json={"items": [{"id": "a1", "status": "mystery"}]}),
    )
    router.on(
        "GET",
        "/api/dispatches",
        httpx.Response(200, json={"items": [{"id": "d1", "status": "mystery"}]}),
    )

    async def scenario() -> tuple[Any, Any, Any]:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(BASE, "operator", "test-password", client=http)
            return (
                (await client.list_executors())[0],
                (await client.list_agents())[0],
                (await client.list_dispatches())[0],
            )

    executor, agent, dispatch = run(scenario())

    assert executor.status == "unknown"
    assert agent.status == "offline"
    assert dispatch.status == "queued"


def test_malformed_item_raises_client_error() -> None:
    router = Router()
    router.on(
        "POST", "/api/auth/login", httpx.Response(200, json={"token": "t1"})
    )
    router.on(
        "GET", "/api/executors", httpx.Response(200, json={"items": [{}]})
    )

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(BASE, "operator", "test-password", client=http)
            await client.list_executors()

    with pytest.raises(AwClientError, match="/api/executors"):
        run(scenario())


def test_login_rejection_raises_auth_error() -> None:
    router = Router()
    router.on(
        "POST",
        "/api/auth/login",
        httpx.Response(401, json={"error": "bad credentials"}),
    )

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(BASE, "operator", "test-password", client=http)
            await client.login()

    with pytest.raises(AwAuthError):
        run(scenario())


def test_login_without_token_raises_auth_error() -> None:
    router = Router()
    router.on("POST", "/api/auth/login", httpx.Response(200, json={"ok": True}))

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(BASE, "operator", "test-password", client=http)
            await client.login()

    with pytest.raises(AwAuthError):
        run(scenario())


def test_server_error_raises_client_error() -> None:
    router = Router()
    router.on(
        "POST", "/api/auth/login", httpx.Response(200, json={"token": "t1"})
    )
    router.on("GET", "/api/dispatches", httpx.Response(503))

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(router)
        ) as http:
            client = AwClient(BASE, "operator", "test-password", client=http)
            await client.list_dispatches()

    with pytest.raises(AwClientError):
        run(scenario())


def test_connection_error_is_wrapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("unreachable", request=request)

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        ) as http:
            client = AwClient(BASE, "operator", "test-password", client=http)
            await client.list_executors()

    with pytest.raises(AwClientError, match="ConnectError"):
        run(scenario())
