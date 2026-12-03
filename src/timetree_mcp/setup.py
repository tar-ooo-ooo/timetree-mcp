import argparse
import getpass
import os
import sys

from .client import TimeTreeClient, TimeTreeError
from .credentials import credentials_path, save_credentials


def main() -> int:
    parser = argparse.ArgumentParser(description="設定 TimeTree MCP 本機登入資料。")
    parser.add_argument("--reset", action="store_true", help="重新輸入並更新已儲存的帳密。")
    args = parser.parse_args()

    path = credentials_path()
    if path.exists() and not args.reset:
        print(f"TimeTree 帳密已設定；不會再次詢問。要更新時執行 `timetree-mcp-setup --reset`。\n{path}")
        return 0

    email = os.getenv("TIMETREE_EMAIL") or input("TimeTree 電子信箱：").strip()
    password = os.getenv("TIMETREE_PASSWORD") or getpass.getpass("TimeTree 密碼（輸入時不會顯示）：")
    if not email or not password:
        print("電子信箱與密碼不可為空。", file=sys.stderr)
        return 1

    try:
        client = TimeTreeClient(email=email, password=password)
        client.login()
        client.list_calendars()
        path = save_credentials(email, password, client.session_cookie)
    except (TimeTreeError, OSError, ValueError) as error:
        print(f"TimeTree 設定失敗：{error}", file=sys.stderr)
        return 1

    print(f"登入成功，已將帳密儲存在本機：{path}")
    return 0
