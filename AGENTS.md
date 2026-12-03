# 專案開發指引

- 使用繁體中文溝通與撰寫 README、文件；程式命名沿用 Python 慣例，維持簡單直白。
- 先看現有程式與文件，再做完成需求所需的最小修改；沿用官方 MCP Python SDK 和 `uv`，不為未來需求預先加抽象或依賴。
- Python 最低版本為 3.11。依賴集中管理在 `pyproject.toml`；依賴變更時同步更新 `uv.lock`。
- MCP 使用 stdio 傳輸；標準輸出只供 MCP 協定使用，不用 `print` 輸出一般訊息。診斷訊息送至標準錯誤。
- TimeTree API 尚未正式公開且可能變動；實作前確認實際請求與回應，不把猜測寫成固定行為。登入透過 Playwright 操作本機 Google Chrome，取得工作階段 Cookie 後呼叫 API；Cookie 失效時用本機帳密重新登入。
- 憑證、Cookie、CSRF token 等敏感資料只從本機環境或未追蹤的設定讀取；不可寫入程式碼、提交 Git 或記錄到日誌。範例設定不得包含真實憑證。
- 使用 `timetree-mcp-setup` 互動式收取帳密並保存在 repo 外；不要把帳密放進命令列參數。
- 開發方式：執行 `uv sync`、`uv run timetree-mcp-setup`，再以 `uv run timetree-mcp` 啟動。
