# timetree-mcp

使用官方 Python SDK 建立的本機 TimeTree MCP Server。

## 執行需求

- Python 3.11 以上
- [uv](https://docs.astral.sh/uv/)

## 啟動

在專案目錄執行：

```sh
uv sync
uv run python server.py
```

Server 使用 MCP stdio 傳輸，會等待 MCP Client 的請求，因此啟動後不會輸出一般文字。目前只有 `server_status` 工具；TimeTree 登入與 API 尚未實作。

## 設定 Codex

將以下內容加入 `~/.codex/config.toml`，並把兩個路徑改成此專案的絕對路徑：

```toml
[mcp_servers.timetree]
command = "uv"
args = [
  "run",
  "--project",
  "/專案絕對路徑/timetree-mcp",
  "python",
  "/專案絕對路徑/timetree-mcp/server.py",
]
```
