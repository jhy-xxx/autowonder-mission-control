"""respx-backed AwClient tests.

``respx`` is an optional test dependency: when it is not installed the module
is skipped instead of failing collection, so the main suite still runs with the
runtime requirements only.
"""

import asyncio
from typing import Any

import httpx
import pytest

respx = pytest.importorskip("respx")

from app.aw_client import AwClient

BASE = "https://platform.test"


def test_respx_login_then_reads_executors() -> None:
    with respx.mock as mock:
        login = mock.post(f"{BASE}/api/auth/login").mock(
            return_value=httpx.Response(200, json={"token": "t1"})
        )
        executors = mock.get(f"{BASE}/api/executors").mock(
            return_value=httpx.Response(
                200, json={"items": [{"id": "e1", "name": "Ex", "status": "online"}]}
            )
        )

        async def scenario() -> list[Any]:
            async with AwClient(BASE, "operator", "test-password") as client:
                return await client.list_executors()

        result = asyncio.run(scenario())

    assert [item.id for item in result] == ["e1"]
    assert login.call_count == 1
    assert executors.call_count == 1
    assert executors.calls[0].request.headers["authorization"] == "Bearer t1"


def test_respx_relogin_on_401() -> None:
    with respx.mock as mock:
        login = mock.post(f"{BASE}/api/auth/login").mock(
            side_effect=[
                httpx.Response(200, json={"token": "stale"}),
                httpx.Response(200, json={"token": "fresh"}),
            ]
        )
        executors = mock.get(f"{BASE}/api/executors").mock(
            side_effect=[
                httpx.Response(401),
                httpx.Response(200, json={"items": [{"id": "e1"}]}),
            ]
        )

        async def scenario() -> list[Any]:
            async with AwClient(BASE, "operator", "test-password") as client:
                return await client.list_executors()

        result = asyncio.run(scenario())

    assert len(result) == 1
    assert login.call_count == 2
    assert executors.calls[1].request.headers["authorization"] == "Bearer fresh"
