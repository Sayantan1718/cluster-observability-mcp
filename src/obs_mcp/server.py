from mcp.server import MCPServer

mcp = MCPServer("cluster-observability")

@mcp.tool()
def ping() -> str:
    """Check that the server is alive"""
    return "pong"

if __name__ == "__main__":
    if os.environ.get("MCP_TRANSPORT") == "http":
        mcp.run(transport="streamable-http", port=3001)
    else:
        mcp.run()