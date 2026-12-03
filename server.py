from mcp.server import MCPServer

mcp = MCPServer("TimeTree MCP")


@mcp.tool()
def server_status() -> str:
    """Confirm the MCP server is running."""
    return "TimeTree MCP server is running."


if __name__ == "__main__":
    mcp.run()
