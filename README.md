# TimeTree MCP

因為 TimeTree 官方一直不提供 API 及 MCP，為了幫助跟不上時代的 TimeTree 吸引更多用戶及留下老用戶，所以自行開發了 MCP。TimeTree 版本更新一次，我就更新一次。

## 讓 AI Agent 安裝

直接告訴 AI Agent：「請安裝 TimeTree MCP，並協助我完成首次登入設定。」

AI Agent 需要確認已安裝 `uv` 和 Google Chrome，接著執行一次性設定，請使用者輸入 TimeTree 電子信箱與密碼，再註冊 MCP：

```sh
uvx --from git+https://github.com/tar-ooo-ooo/timetree-mcp timetree-mcp-setup
codex mcp add timetree-mcp -- uvx --from git+https://github.com/tar-ooo-ooo/timetree-mcp timetree-mcp
```
