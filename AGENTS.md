# 專案開發指引

- 使用繁體中文溝通與撰寫 README、文件；程式命名沿用 Python 慣例，維持簡單直白。
- 先看現有程式與文件，再做完成需求所需的最小修改；沿用官方 MCP Python SDK 和 `uv`，不為未來需求預先加抽象或依賴。
- Python 最低版本為 3.11。依賴集中管理在 `pyproject.toml`；依賴變更時同步更新 `uv.lock`。
- MCP 使用 stdio 傳輸；標準輸出只供 MCP 協定使用，不用 `print` 輸出一般訊息。診斷訊息送至標準錯誤。
- TimeTree API 尚未正式公開且可能變動；實作前確認實際請求與回應，不把猜測寫成固定行為。登入透過 Playwright 操作本機 Google Chrome，取得工作階段 Cookie 後呼叫 API；Cookie 失效時用本機帳密重新登入。
- 新增行事曆預設用途為私人；其他用途只使用 TimeTree 網頁已觀察到的選項。
- 刪除行事曆前，先呼叫 `prepare_calendar_deletion` 取得名稱與一次性確認碼，再說明目前帳號會被移除、行程可能一併刪除且無法復原；共用行事曆可能只是讓目前帳號離開。必須等使用者明確同意後，才在確認碼有效時呼叫 `delete_calendar`；若使用者拒絕或取消，呼叫 `cancel_calendar_deletion` 讓確認碼立即失效。
- 刪除事件前先列出事件標題與時間，取得使用者明確同意後才呼叫 `delete_event`。
- 修改為全天事件時，必須同時提供起訖時間戳及 `UTC` 時區。
- 新增行程或修改行程標籤前，先列出該行事曆自訂標籤名稱並詢問使用者；不可預設標籤，也不可沿用其他行事曆的標籤。
- 新增行程前先列出該行事曆成員；使用者未指定參加者時先詢問。依使用者選擇傳入 `attendee_user_ids`，只向使用者顯示成員名稱，不顯示 ID。
- 憑證、Cookie、CSRF token 等敏感資料只從本機環境或未追蹤的設定讀取；不可寫入程式碼、提交 Git 或記錄到日誌。範例設定不得包含真實憑證。
- 使用 `timetree-mcp-setup` 互動式收取帳密並保存在 repo 外；不要把帳密放進命令列參數。
- 開發方式：執行 `uv sync`、`uv run timetree-mcp-setup`，再以 `uv run timetree-mcp` 啟動。
