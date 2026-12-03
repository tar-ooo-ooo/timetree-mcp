# TimeTree MCP

因為 TimeTree 官方一直不提供 API 及 MCP，為了幫助跟不上時代的 TimeTree 吸引更多用戶及留下老用戶，所以自行開發了 MCP。TimeTree 版本更新一次，我就更新一次。

## 讓 AI Agent 安裝

直接告訴 AI Agent：「請安裝 TimeTree MCP，並協助我完成首次登入設定。」

AI Agent 需要確認已安裝 `uv` 和 Google Chrome，接著執行一次性設定，請使用者輸入 TimeTree 電子信箱與密碼，再註冊 MCP：

```sh
uvx --from git+https://github.com/tar-ooo-ooo/timetree-mcp timetree-mcp-setup
codex mcp add timetree-mcp -- uvx --from git+https://github.com/tar-ooo-ooo/timetree-mcp timetree-mcp
```

## MCP 工具

| 工具 | 用途 |
| --- | --- |
| `list_calendars` | 列出可使用的行事曆。 |
| `create_calendar` | 建立行事曆，預設用途為私人。 |
| `prepare_calendar_deletion` | 準備刪除行事曆並取得一次性確認碼，不會直接刪除。 |
| `cancel_calendar_deletion` | 取消刪除並讓確認碼失效。 |
| `delete_calendar` | 將目前帳號從指定行事曆移除；需先取得使用者明確同意。 |
| `list_event_labels` | 列出指定行事曆的標籤名稱。 |
| `list_events` | 依行事曆、日期範圍或關鍵字查詢行程。 |
| `list_event_activities` | 查詢指定行程的活動紀錄與留言。 |
| `create_event` | 新增行程。 |
| `update_event` | 修改指定行程。 |
| `delete_event` | 刪除指定行程；需先取得使用者明確同意。 |
