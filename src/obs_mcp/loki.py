from dataclasses import dataclass
from datetime import datetime, timezone


import httpx

MAX_LINE = 500

class LokiError(Exception):
    pass

@dataclass
class LogEntry:
    time: str
    level: str
    line: str

def _iso(nanoseconds: int) -> str:
    when = datetime.fromtimestamp(nanoseconds / 1e9, tz=timezone.utc)
    return when.isoformat(timespec="milliseconds")

async def recent_logs(
    http: httpx.AsyncClient, logql: str, since: str, limit: int
) -> list[LogEntry]:
    resp = await http.get(
        "loki/api/v1/query_range",
        params={
            "query": logql,
            "since": since,
            "limit": limit,
            "direction": "backward",
        },
    )
    if resp.status_code != 200:
        raise LokiError(f"Failed to query logs: HTTP {resp.status_code}: {resp.text[:200]}")
    
    try:
        streams = resp.json()["data"]["result"]
    except (ValueError, KeyError, TypeError):
        raise LokiError("unexpected reply from Loki") from None

    found = []
    for stream in streams:
        level = stream["stream"].get("level", "")
        for stamp, line in stream["values"]:
            found.append((int(stamp), level, line))
        
    found.sort(reverse=True)
    return [
        LogEntry(time=_iso(stamp), level=level, line=line[:MAX_LINE])
        for stamp, level, line in found[:limit]
    ]