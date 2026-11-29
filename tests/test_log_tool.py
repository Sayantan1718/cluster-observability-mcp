import httpx
import pytest
from mcp import Client

from obs_mcp import server


async def call_logs(monkeypatch, handler, **args):
    monkeypatch.setattr(server, "_http_transport", httpx.MockTransport(handler))
    async with Client(server.mcp) as client:
        return await client.call_tool("get_recent_logs", args)


def one_stream_reply() -> httpx.Response:
    streams = [
        {
            "stream": {"level": "error", "service": "checkout"},
            "values": [["1700000002000000000", '{"msg": "boom"}']],
        }
    ]
    body = {"status": "success", "data": {"resultType": "streams", "result": streams}}
    return httpx.Response(200, json=body)


@pytest.mark.anyio
async def test_returns_lines_and_the_query_used(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.url.params)
        return one_stream_reply()

    result = await call_logs(
        monkeypatch, handler, service="checkout", level="error"
    )

    assert not result.is_error
    data = result.structured_content
    assert data["query"] == '{service="checkout",level="error"}'
    assert data["entries"][0]["line"] == '{"msg": "boom"}'
    assert data["entries"][0]["level"] == "error"
    assert seen["since"] == "15m"
    assert seen["limit"] == "20"


@pytest.mark.anyio
async def test_level_can_be_left_out(monkeypatch):
    result = await call_logs(
        monkeypatch, lambda request: one_stream_reply(), service="checkout"
    )

    assert not result.is_error
    assert result.structured_content["query"] == '{service="checkout"}'


@pytest.mark.anyio
async def test_limit_is_capped_at_100(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.url.params)
        return one_stream_reply()

    await call_logs(monkeypatch, handler, service="checkout", limit=500)

    assert seen["limit"] == "100"


@pytest.mark.anyio
async def test_unknown_level_never_reaches_loki(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return one_stream_reply()

    result = await call_logs(monkeypatch, handler, service="checkout", level="debug")

    assert result.is_error
    assert calls == []


@pytest.mark.anyio
async def test_bad_window_never_reaches_loki(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return one_stream_reply()

    result = await call_logs(
        monkeypatch, handler, service="checkout", window="1h} or {job=~\".+\""
    )

    assert result.is_error
    assert "bad window" in result.content[0].text
    assert calls == []


@pytest.mark.anyio
async def test_loki_down_is_a_tool_error(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    result = await call_logs(monkeypatch, handler, service="checkout")

    assert result.is_error
    assert "Loki" in result.content[0].text


@pytest.mark.anyio
async def test_tool_is_listed_with_an_output_schema():
    async with Client(server.mcp) as client:
        listing = await client.list_tools()
    tool = next(t for t in listing.tools if t.name == "get_recent_logs")
    assert "entries" in tool.output_schema["properties"]