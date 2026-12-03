# TimeTree MCP

使用 Python 與官方 MCP SDK 的本機 stdio MCP。Codex 需要時才啟動程序，不會常駐；agent 可直接從 GitHub 安裝，不必手動 clone 專案。

TimeTree 網頁 API 沒有公開文件，登入流程或端點變動時，本 MCP 可能需要更新。登入會由 Playwright 操作本機 Google Chrome，再以取得的工作階段呼叫 API。

## 讓 agent 安裝

請 agent 執行以下設定：

1. 若尚未安裝 `uv`，先協助安裝。
2. 確認已安裝 Google Chrome。
3. 執行一次性設定命令，讓使用者在終端輸入 TimeTree 電子信箱與密碼。密碼輸入時不顯示；程式會開啟 Chrome 登入驗證，再儲存帳密。
4. 用 Codex CLI 註冊 MCP；若已註冊就跳過。

```sh
uvx --from git+https://github.com/tar-ooo-ooo/timetree-mcp timetree-mcp-setup
codex mcp add timetree-mcp -- uvx --from git+https://github.com/tar-ooo-ooo/timetree-mcp timetree-mcp
```

`timetree-mcp-setup` 會把帳密與登入工作階段存至本機設定目錄的 `timetree-mcp/credentials.json`，POSIX 系統限制為目前使用者可讀寫。憑證不會放入 GitHub 套件或 Codex MCP 設定。設定檔是本機明文檔案；需要更換帳密時執行：

```sh
uvx --from git+https://github.com/tar-ooo-ooo/timetree-mcp timetree-mcp-setup --reset
```

MCP 優先使用本機保存的工作階段 Cookie；TimeTree 拒絕工作階段時會用保存的帳密透過 Chrome 重新登入並重試一次。CSRF token 只保存在程序記憶體。

## MCP 工具

| 工具 | 用途 |
| --- | --- |
| `list_calendars` | 列出可使用的行事曆及 ID。 |
| `list_events` | 依行事曆 ID、時間範圍或關鍵字列出事件；預設最多回傳 100 筆。 |
| `list_event_activities` | 讀取指定事件的活動紀錄與留言。 |

`list_events` 的 `start_after` 和 `start_before` 使用 Unix 毫秒時間戳；前者含界線，後者不含界線。未提供日期範圍與關鍵字時，預設列出現在之後的事件。指定關鍵字但未指定日期時，會搜尋完整同步結果。`limit` 最多可設為 500。TimeTree 的同步 API 以游標分批回傳，日期與關鍵字篩選由本機完成。

## 本機開發

```sh
uv sync
uv run timetree-mcp-setup
uv run timetree-mcp
```

登入資料保存在使用者設定目錄，不會寫進 repo。若只是執行 MCP 且已完成一次設定，直接使用 `uv run timetree-mcp` 即可。
