import math
import httpx

class PrometheusError(Exception):
    pass

async def instant_query(http: httpx.AsyncClient, promql: str) -> list[dict]:
    resp = await http.get("/api/v1/query", params={"query": promql})
    try:
        body = resp.json()
    except ValueError:
        raise PrometheusError(f"HTTP {resp.status_code}, reply was not JSON") from None
    if body.get("status") != "success":
        raise PrometheusError(body.get("error", f"HTTP {resp.status_code}"))
    return body["data"]["result"]


def first_value(samples: list[dict]) -> float | None:
    if not samples:
        return None
    number = float(samples[0]["value"][1])
    return None if math.isnan(number) else number