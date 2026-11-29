import httpx
import pytest
from mcp import Client

from obs_mcp import server

pytestmark = pytest.mark.anyio


async def test_bad_namespace_is_a_tool_error():
    async with Client(server.mcp) as client:
        result = await client.call_tool("get_pod_status", {"namespace": "Bad_NS"})
    assert result.is_error


async def test_pods_come_back_structured(monkeypatch):
    pod = {
        "metadata": {"name": "crasher-1", "creationTimestamp": "2026-11-30T10:00:00Z"},
        "status": {
            "phase": "Running",
            "containerStatuses": [
                {
                    "ready": False,
                    "restartCount": 3,
                    "state": {"waiting": {"reason": "CrashLoopBackOff"}},
                }
            ],
        },
    }

    def handler(request):
        return httpx.Response(200, json={"items": [pod]})

    monkeypatch.setattr(server, "_http_transport", httpx.MockTransport(handler))
    async with Client(server.mcp) as client:
        result = await client.call_tool("get_pod_status", {"namespace": "demo"})
    assert result.structured_content["pods"][0]["status"] == "CrashLoopBackOff"