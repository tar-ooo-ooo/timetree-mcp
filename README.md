# TimeTree MCP

讓 AI agent 依照使用者指示查詢及管理 TimeTree。使用者只需請 agent 安裝本 MCP；完成登入後，直接用自然語言交辦行程操作。

## 安裝與初次登入

請 agent 安裝本 MCP、確認 `uv` 與 Google Chrome 可用，並完成以下設定：

1. 執行一次性設定，請使用者輸入 TimeTree 電子信箱與密碼。輸入密碼時不顯示；程式會開啟 Chrome 完成登入。
2. 註冊 MCP。若已註冊就更新既有設定。
3. 告訴使用者安裝完成；之後可直接提出 TimeTree 操作需求。

```sh
uvx --from git+https://github.com/tar-ooo-ooo/timetree-mcp timetree-mcp-setup
codex mcp add timetree-mcp -- uvx --from git+https://github.com/tar-ooo-ooo/timetree-mcp timetree-mcp
```

登入資料與工作階段保存在本機設定目錄的 `timetree-mcp/credentials.json`，POSIX 系統限制為目前使用者可讀寫。這是本機明文設定檔，不會放入 GitHub 套件或 MCP 設定。需要重新設定時，請使用者要求 agent 重新執行 `timetree-mcp-setup --reset`。

## 使用方式

安裝完成後，使用者可直接說：

- 「幫我查 TimeTree 的『行事曆名稱』下週的行程。」
- 「在 TimeTree 的『行事曆名稱』新增一個明天下午的行程。」
- 「把 TimeTree 的『行事曆名稱』裡剛剛那個行程改到晚上七點。」
- 「新增一個私人行事曆，名稱叫『自訂名稱』。」
- 「刪除『自訂名稱』行事曆。」

新增行程或更改標籤前，agent 必須先用 `list_event_labels` 列出該行事曆有名稱的標籤，詢問使用者選哪個，再依使用者選擇操作。不可自行猜標籤或把其他行事曆的標籤套過來。標籤只用名稱溝通，內部 ID 不需顯示給使用者。

新增行事曆預設用途為私人；TimeTree 也支援家人、情人、工作、朋友、輪班表、課表、學校活動、社團、興趣及其他用途。刪除前，agent 必須先告知使用者行事曆名稱、目前帳號會被移除，以及 TimeTree 提示行程可能一併刪除且無法復原；共用行事曆可能只是讓目前帳號離開。取得明確同意後才能呼叫 `delete_calendar`，並傳入使用者確認過的完整行事曆名稱。

## MCP 工具

| 工具 | 用途 |
| --- | --- |
| `list_calendars` | 列出可使用的行事曆及 ID。 |
| `create_calendar` | 建立行事曆；預設用途為私人。 |
| `delete_calendar` | 將目前帳號從行事曆移除；呼叫前必須取得使用者明確同意。 |
| `list_event_labels` | 列出指定行事曆有名稱的標籤名稱。 |
| `list_events` | 依行事曆、時間範圍或關鍵字列出事件；預設最多 100 筆。 |
| `list_event_activities` | 讀取指定事件的活動紀錄與留言。 |
| `create_event` | 新增事件；依使用者選定的標籤名稱建立。全天事件使用 UTC。 |
| `update_event` | 修改指定事件提供的欄位；改標籤前須先詢問使用者。 |

新增事件會將目前帳號設為參與者；目前不支援自選參與者、提醒或重複規則。單日全天事件的起訖時間戳可相同，時區為 `UTC`。TimeTree 網頁 API 沒有公開文件，端點變動時本 MCP 可能需要更新。

`list_events` 的 `start_after` 和 `start_before` 使用 Unix 毫秒時間戳；前者含界線，後者不含界線。未指定日期範圍與關鍵字時，預設列出現在之後的事件；指定關鍵字但未指定日期時，搜尋完整同步結果。
