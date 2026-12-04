import json

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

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
def create_calendar(name: str, purpose: str = "private") -> str:
    """新增行事曆；用途可選 family、private、lover、work、friend、work_schedule、lesson、school_event、circle、hobby、other，預設 private。"""
    return _json(client.create_calendar(name, purpose))


@mcp.tool()
def prepare_calendar_deletion(calendar_id: str) -> str:
    """準備刪除指定行事曆並回傳 5 分鐘有效的一次性確認碼；不會刪除。先告知使用者行事曆名稱與影響，再等待明確同意。"""
    return _json(client.prepare_calendar_deletion(calendar_id))


@mcp.tool()
def cancel_calendar_deletion(calendar_id: str, confirmation_token: str) -> str:
    """使用者拒絕或取消刪除時，立即讓該行事曆的一次性確認碼失效。"""
    return _json(client.cancel_calendar_deletion(calendar_id, confirmation_token))


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def delete_calendar(calendar_id: str, confirmation_token: str) -> str:
    """移除目前帳號的行事曆。只有使用者明確同意後，才用 prepare_calendar_deletion 回傳的一次性確認碼呼叫。"""
    return _json(client.delete_calendar(calendar_id, confirmation_token))


@mcp.tool()
def list_event_labels(calendar_id: str) -> str:
    """列出指定行事曆有名稱的標籤；新增或改標籤前先向使用者詢問要用哪個名稱。"""
    return _json(client.list_event_labels(calendar_id))


@mcp.tool()
def list_calendar_members(calendar_id: str) -> str:
    """列出指定行事曆的有效成員及內部 user_id；向使用者顯示名稱，不顯示 ID。"""
    return _json(client.list_calendar_members(calendar_id))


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


@mcp.tool()
def create_event(
    calendar_id: str,
    title: str,
    start_at: int,
    start_timezone: str,
    end_at: int,
    end_timezone: str,
    label_name: str,
    all_day: bool = False,
    note: str | None = None,
    location: str | None = None,
    url: str | None = None,
    attendee_user_ids: list[int] | None = None,
) -> str:
    """新增事件並直接寫入；時間用 Unix 毫秒，全天事件用 UTC。先列出標籤與成員，未指定參加者時先詢問，再傳入使用者選擇的 attendee_user_ids。"""
    return _json(
        client.create_event(
            calendar_id,
            title,
            start_at,
            start_timezone,
            end_at,
            end_timezone,
            label_name,
            all_day,
            note,
            location,
            url,
            attendee_user_ids,
        )
    )


@mcp.tool()
def update_event(
    calendar_id: str,
    event_uuid: str,
    title: str | None = None,
    start_at: int | None = None,
    start_timezone: str | None = None,
    end_at: int | None = None,
    end_timezone: str | None = None,
    all_day: bool | None = None,
    note: str | None = None,
    location: str | None = None,
    url: str | None = None,
    label_name: str | None = None,
) -> str:
    """修改指定 TimeTree 事件；只更新提供的欄位。更改標籤前先詢問使用者；修改為全天事件時需提供起訖時間與 UTC 時區。"""
    return _json(
        client.update_event(
            calendar_id,
            event_uuid,
            title,
            start_at,
            start_timezone,
            end_at,
            end_timezone,
            all_day,
            note,
            location,
            url,
            label_name,
        )
    )


@mcp.tool(annotations=ToolAnnotations(destructive_hint=True))
def delete_event(calendar_id: str, event_uuid: str) -> str:
    """刪除指定事件。呼叫前先列出事件，向使用者確認標題與時間，取得明確同意後再刪除。"""
    return _json(client.delete_event(calendar_id, event_uuid))


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
