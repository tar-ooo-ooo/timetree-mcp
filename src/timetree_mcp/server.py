import json

from mcp.server import MCPServer

from .client import TimeTreeClient


mcp = MCPServer("TimeTree MCP")
client = TimeTreeClient()


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


@mcp.tool()
def list_calendars() -> str:
    """列出 TimeTree 帳號可使用的行事曆及 ID。"""
    return _json(client.list_calendars())


@mcp.tool()
def list_events(
    calendar_id: str,
    start_after: int | None = None,
    start_before: int | None = None,
    query: str | None = None,
    limit: int = 100,
) -> str:
    """列出行事曆事件。時間範圍使用 Unix 毫秒；未指定日期與關鍵字時只列出未來事件。"""
    return _json(
        client.list_events(calendar_id, start_after, start_before, query, limit)
    )


@mcp.tool()
def list_event_activities(calendar_id: str, event_uuid: str) -> str:
    """列出事件的活動紀錄與留言。"""
    return _json(client.list_event_activities(calendar_id, event_uuid))


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
