import httpx
import pytest
from mcp import Client

from obs_mcp import server


async def call_error_rate(monkeypatch, handler, **args):
    monkeypatch.setattr(server, "_http_transport", httpx.MockTransport(handler))
    async with Client(server.mcp) as client:
        return await client.call_tool("get_error_rate", args)


def vector_reply(result: list) -> httpx.Response:
    body = {"status": "success", "data": {"resultType": "vector", "result": result}}
    return httpx.Response(200, json=body)


@pytest.mark.anyio
async def test_returns_the_ratio_and_the_query_used(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return vector_reply([{"metric": {}, "value": [1.0, "0.02"]}])

    result = await call_error_rate(
        monkeypatch, handler, service="checkout", window="10m"
    )

    assert not result.is_error
    data = result.structured_content
    assert data["service"] == "checkout"
    assert data["error_rate"] == 0.02
    assert "[10m]" in data["query"]


@pytest.mark.anyio
async def test_no_traffic_gives_null_not_zero(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return vector_reply([])

    result = await call_error_rate(monkeypatch, handler, service="checkout")

    assert not result.is_error
    assert result.structured_content["error_rate"] is None


@pytest.mark.anyio
async def test_bad_window_is_rejected_before_prometheus_is_called(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return vector_reply([])

    result = await call_error_rate(
        monkeypatch, handler, service="checkout", window="5m) or (up"
    )

    assert result.is_error
    assert "bad window" in result.content[0].text
    assert calls == []


@pytest.mark.anyio
async def test_prometheus_down_is_a_tool_error(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    result = await call_error_rate(monkeypatch, handler, service="checkout")

    assert result.is_error
    assert "Prometheus" in result.content[0].text


@pytest.mark.anyio
async def test_tool_is_listed_with_an_output_schema():
    async with Client(server.mcp) as client:
        listing = await client.list_tools()
    tool = next(t for t in listing.tools if t.name == "get_error_rate")
    assert "error_rate" in tool.output_schema["properties"]