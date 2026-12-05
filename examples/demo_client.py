import json
import sys

import anyio
from mcp import Client

URL = "http://localhost:3001/mcp"

CALLS = [
    ("get_error_rate", {"service": "payments", "window": "5m"}),
    ("get_recent_logs", {"service": "payments", "level": "error", "window": "15m", "limit": 3}),
    ("get_pod_status", {"namespace": "demo"}),
    ("get_pod_status", {"namespace": "default"}),
]


async def main() -> list[str]:
    lines: list[str] = []

    def say(text: str = "") -> None:
        print(text)
        lines.append(text)

    async with Client(URL) as client:
        say(f"protocol version: {client.protocol_version}")
        say(f"server: {client.server_info.name}")
        tools = await client.list_tools()
        say("tools: " + ", ".join(t.name for t in tools.tools))

        for name, args in CALLS:
            say(f"\n> {name} {json.dumps(args)}")
            result = await client.call_tool(name, args)
            if result.is_error:
                say("ERROR: " + result.content[0].text)
            else:
                say(json.dumps(result.structured_content, indent=2))
    return lines


if __name__ == "__main__":
    lines = anyio.run(main)
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")