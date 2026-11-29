import httpx
import pytest

from obs_mcp.loki import MAX_LINE, LokiError, recent_logs


def client_for(handler):
    return httpx.AsyncClient(
        base_url="http://loki.test", transport=httpx.MockTransport(handler)
    )


def streams_reply(streams: list) -> httpx.Response:
    body = {"status": "success", "data": {"resultType": "streams", "result": streams}}
    return httpx.Response(200, json=body)


@pytest.mark.anyio
async def test_entries_are_merged_newest_first():
    streams = [
        {
            "stream": {"level": "error"},
            "values": [["1700000000000000000", "a"], ["1700000002000000000", "c"]],
        },
        {"stream": {"level": "warn"}, "values": [["1700000001000000000", "b"]]},
    ]

    async with client_for(lambda request: streams_reply(streams)) as http:
        entries = await recent_logs(http, "{service=\"x\"}", "5m", 10)

    assert [e.line for e in entries] == ["c", "b", "a"]
    assert entries[0].level == "error"
    assert entries[0].time == "2023-11-14T22:13:22.000+00:00"


@pytest.mark.anyio
async def test_limit_is_applied_after_merging():
    values = [[str(1700000000000000000 + i), "x"] for i in range(5)]
    streams = [{"stream": {"level": "info"}, "values": values}]

    async with client_for(lambda request: streams_reply(streams)) as http:
        entries = await recent_logs(http, "{service=\"x\"}", "5m", 2)

    assert len(entries) == 2


@pytest.mark.anyio
async def test_long_lines_are_cut():
    streams = [{"stream": {}, "values": [["1700000000000000000", "x" * 600]]}]

    async with client_for(lambda request: streams_reply(streams)) as http:
        entries = await recent_logs(http, "{service=\"x\"}", "5m", 5)

    assert len(entries[0].line) == MAX_LINE
    assert entries[0].level == ""


@pytest.mark.anyio
async def test_sends_the_expected_parameters():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.url.params)
        seen["path"] = request.url.path
        return streams_reply([])

    async with client_for(handler) as http:
        await recent_logs(http, '{service="checkout"}', "15m", 20)

    assert seen == {
        "path": "/loki/api/v1/query_range",
        "query": '{service="checkout"}',
        "since": "15m",
        "limit": "20",
        "direction": "backward",
    }


@pytest.mark.anyio
async def test_error_status_raises_with_loki_text():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="parse error at line 1")

    async with client_for(handler) as http:
        with pytest.raises(LokiError, match="parse error"):
            await recent_logs(http, "{", "5m", 5)


@pytest.mark.anyio
async def test_odd_reply_shape_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"hello": "world"})

    async with client_for(handler) as http:
        with pytest.raises(LokiError, match="unexpected"):
            await recent_logs(http, "{}", "5m", 5)