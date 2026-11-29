import httpx
import pytest

from obs_mcp.prometheus import PrometheusError, first_value, instant_query


def client_for(handler):
    return httpx.AsyncClient(
        base_url="http://prom.test", transport=httpx.MockTransport(handler)
    )


def test_first_value_turns_the_text_number_into_a_float():
    assert first_value([{"metric": {}, "value": [1700000000.0, "0.25"]}]) == 0.25


def test_first_value_of_nothing_is_none():
    assert first_value([]) is None


def test_first_value_nan_is_none():
    assert first_value([{"metric": {}, "value": [1.0, "NaN"]}]) is None


@pytest.mark.anyio
async def test_instant_query_returns_the_result_list():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/query"
        assert request.url.params["query"] == "up"
        body = {
            "status": "success",
            "data": {
                "resultType": "vector",
                "result": [{"metric": {}, "value": [1.0, "1"]}],
            },
        }
        return httpx.Response(200, json=body)

    async with client_for(handler) as http:
        result = await instant_query(http, "up")
    assert result[0]["value"][1] == "1"


@pytest.mark.anyio
async def test_instant_query_surfaces_prometheus_error_text():
    def handler(request: httpx.Request) -> httpx.Response:
        body = {"status": "error", "errorType": "bad_data", "error": "parse error"}
        return httpx.Response(400, json=body)

    async with client_for(handler) as http:
        with pytest.raises(PrometheusError, match="parse error"):
            await instant_query(http, "up{")


@pytest.mark.anyio
async def test_instant_query_rejects_non_json_reply():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="bad gateway")

    async with client_for(handler) as http:
        with pytest.raises(PrometheusError, match="502"):
            await instant_query(http, "up")