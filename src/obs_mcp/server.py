import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from obs_mcp.prometheus import PrometheusError, instant_query, first_value
from obs_mcp.queries import error_rate_query


_http_transport : httpx.AsyncBaseTransport | None = None

@dataclass
class AppContext:
    prom: httpx.AsyncClient

@asynccontextmanager
async def app_lifespan(server: MCPServer) -> AsyncIterator[AppContext]:
    base_url = os.environ.get("PROMETHEUS_URL", "http://localhost:9090")
    prom = httpx.AsyncClient(base_url=base_url, timeout=10.0, transport=_http_transport)
    try:
        yield AppContext(prom=prom)
    finally:
        await prom.aclose()

mcp = MCPServer("cluster-observability", lifespan=app_lifespan)

@dataclass
class ErrorRate:
    service: str
    window: str
    error_rate: float | None
    query: str

@mcp.tool()
def ping() -> str:
    """Check that the observability service is up and running."""
    return "pong"

@mcp.tool()
async def get_error_rate(service: str, ctx: Context[AppContext], window: str = "5m") -> ErrorRate:
    """Share of a service's HTTP requests that failed with a 5xx status.
    
    window is a duration such as 30s, 5m, 1h or 7d. error_rate is a ratio from 0 to 1, so 0.02 means 2% of requests failed. It is null when the service had no traffic
    in the window.
    """
    try:
        promql = error_rate_query(service, window)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc

    prom = ctx.request_context.lifespan_context.prom
    try:
        samples = await instant_query(prom, promql)
    except (httpx.HTTPError, PrometheusError) as exc:
        raise ToolError(f"Prometheus query failed: {exc}") from exc

    return ErrorRate(
        service=service,
        window=window,
        error_rate=first_value(samples),
        query=promql,
    )

if __name__ == "__main__":
    if os.environ.get("MCP_TRANSPORT") == "http":
        mcp.run_http(transport="streamable-http", port=3001)
    else:
        mcp.run()