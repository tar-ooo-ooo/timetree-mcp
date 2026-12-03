import json
import os
import re
import threading
import time
from http.client import HTTPException
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener

from playwright.sync_api import Error as PlaywrightError, sync_playwright

from .credentials import load_credentials, save_credentials


BASE_URL = "https://timetreeapp.com"
SESSION_COOKIE = "_session_id"
TIMETREEA = "web/2.1.0/zh-TW"
MAX_EVENT_PAGES = 200
EVENT_FIELDS = (
    "uuid", "calendar_id", "title", "all_day", "start_at", "start_timezone",
    "end_at", "end_timezone", "category", "label_id", "location", "url",
    "note", "recurrences", "parent_id", "updated_at",
)


class TimeTreeError(RuntimeError):
    pass


class _APIError(TimeTreeError):
    def __init__(self, status: int, code: int | None = None):
        self.status = status
        self.code = code
        self.auth_expired = status == 401 or code in (-493, -1)
        super().__init__(f"TimeTree API returned HTTP {status} (code {code}).")


class _CsrfParser(HTMLParser):
    token: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "meta":
            values = dict(attrs)
            if values.get("name", "").lower() == "csrf-token":
                self.token = values.get("content")


class TimeTreeClient:
    def __init__(self, email: str | None = None, password: str | None = None) -> None:
        self.email = email or os.getenv("TIMETREE_EMAIL", "")
        self.password = password or os.getenv("TIMETREE_PASSWORD", "")
        self.session_cookie = ""
        self.opener = build_opener()
        self.csrf_token: str | None = None
        self.lock = threading.RLock()

    def login(self) -> None:
        with self.lock:
            self._login()

    def _has_session(self) -> bool:
        return bool(self.session_cookie)

    @staticmethod
    def _extract_csrf(page: str) -> str | None:
        parser = _CsrfParser()
        parser.feed(page)
        return parser.token

    @staticmethod
    def _error_code(body: bytes) -> int | None:
        try:
            error = json.loads(body).get("error", {})
            code = error.get("code") if isinstance(error, dict) else None
            return code if isinstance(code, int) else None
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            return None

    def _raw_request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        *,
        accept: str = "application/json",
        csrf: bool = True,
    ) -> dict | list | str | None:
        headers = {"Accept": accept, "X-Timetreea": TIMETREEA}
        if self.session_cookie:
            headers["Cookie"] = f"{SESSION_COOKIE}={self.session_cookie}"
        if path.startswith("/api/"):
            headers["Origin"] = BASE_URL
            headers["Referer"] = f"{BASE_URL}/"
        if body is not None:
            headers["Content-Type"] = "application/json"
        if csrf and self.csrf_token:
            headers["X-CSRF-Token"] = self.csrf_token
        data = json.dumps(body).encode() if body is not None else None
        request = Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)

        try:
            with self.opener.open(request, timeout=30) as response:
                raw = response.read()
                content_type = response.headers.get("Content-Type", "")
                if path.startswith("/api/") and "/signin" in response.geturl():
                    raise _APIError(401)
        except HTTPError as error:
            raw = error.read()
            raise _APIError(error.code, self._error_code(raw)) from None
        except (URLError, TimeoutError, HTTPException, OSError):
            raise TimeTreeError("無法連線至 TimeTree API。") from None

        if not raw:
            return None
        if "json" in content_type.lower():
            try:
                result = json.loads(raw)
            except json.JSONDecodeError:
                raise TimeTreeError("TimeTree 回傳了無法解析的 JSON。") from None
            if isinstance(result, dict):
                code = self._error_code(raw)
                if code in (-493, -1):
                    raise _APIError(200, code)
            return result
        return raw.decode("utf-8", errors="replace")

    def _login(self, force: bool = False) -> None:
        loaded_credentials = not self.email or not self.password
        saved_cookie = ""
        if not self.email or not self.password:
            try:
                saved_email, saved_password, saved_cookie = load_credentials()
            except ValueError as error:
                raise TimeTreeError(str(error)) from None
            self.email = self.email or saved_email
            self.password = self.password or saved_password
        if not self.email or not self.password:
            raise TimeTreeError("尚未設定登入資料；請先執行 `timetree-mcp-setup`。")

        if saved_cookie and not force:
            self.session_cookie = saved_cookie
            self._refresh_csrf()
            return

        self.session_cookie = ""
        self.csrf_token = None
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="chrome", headless=False)
                try:
                    context = browser.new_context(locale="zh-TW")
                    page = context.new_page()
                    page.goto(f"{BASE_URL}/signin", wait_until="domcontentloaded")
                    page.locator('[data-test-id="signin-form-email"]').fill(self.email)
                    page.locator('[data-test-id="signin-form-password"]').fill(self.password)
                    page.locator('[data-test-id="signin-form-submit"]').click()
                    page.wait_for_url(f"{BASE_URL}/calendars**", timeout=60_000)
                    self.session_cookie = next(
                        (
                            cookie["value"]
                            for cookie in context.cookies(BASE_URL)
                            if cookie["name"] == SESSION_COOKIE
                        ),
                        "",
                    )
                finally:
                    browser.close()
        except PlaywrightError:
            raise TimeTreeError(
                "TimeTree 瀏覽器登入失敗；請確認帳密、Google Chrome 與帳號驗證狀態。"
            ) from None

        if not self._has_session():
            raise TimeTreeError("TimeTree 登入未建立有效工作階段。")

        if loaded_credentials or force:
            save_credentials(self.email, self.password, self.session_cookie)
        self._refresh_csrf()

    def _refresh_csrf(self) -> None:
        try:
            page = self._raw_request("GET", "/", accept="text/html", csrf=False)
        except TimeTreeError:
            return
        if isinstance(page, str):
            self.csrf_token = self._extract_csrf(page)

    def _request(self, method: str, path: str, query: dict | None = None) -> dict | list | str | None:
        if query:
            path = f"{path}?{urlencode(query)}"
        with self.lock:
            if not self._has_session():
                self._login()
            try:
                return self._raw_request(method, path)
            except _APIError as error:
                if not error.auth_expired:
                    raise
                self._login(force=True)
                return self._raw_request(method, path)

    def list_calendars(self) -> list[dict]:
        response = self._request("GET", "/api/v2/calendars")
        calendars = response.get("calendars") if isinstance(response, dict) else None
        if not isinstance(calendars, list):
            raise TimeTreeError("TimeTree 沒有回傳行事曆清單。")
        return [
            {key: calendar[key] for key in ("id", "name") if key in calendar}
            for calendar in calendars
            if isinstance(calendar, dict) and not calendar.get("deactivated_at")
        ]

    def list_events(
        self,
        calendar_id: str,
        start_after: int | None = None,
        start_before: int | None = None,
        query: str | None = None,
        limit: int = 100,
    ) -> dict:
        self._validate_id(calendar_id, "calendar_id")
        if start_after is not None and (isinstance(start_after, bool) or not isinstance(start_after, int)):
            raise TimeTreeError("start_after 必須是 Unix 毫秒時間戳。")
        if start_before is not None and (isinstance(start_before, bool) or not isinstance(start_before, int)):
            raise TimeTreeError("start_before 必須是 Unix 毫秒時間戳。")
        if start_after is not None and start_before is not None and start_after >= start_before:
            raise TimeTreeError("start_after 必須早於 start_before。")
        if not 1 <= limit <= 500:
            raise TimeTreeError("limit 必須介於 1 到 500。")

        events_by_uuid: dict[str, dict] = {}
        cursor: int | None = None
        seen_cursors: set[int] = set()
        for _ in range(MAX_EVENT_PAGES):
            query_params = {"since": cursor} if cursor is not None else None
            response = self._request(
                "GET", f"/api/v1/calendar/{calendar_id}/events/sync", query_params
            )
            if not isinstance(response, dict) or not isinstance(response.get("events"), list):
                raise TimeTreeError("TimeTree 沒有回傳事件清單。")
            for event in response["events"]:
                if not isinstance(event, dict):
                    continue
                event_uuid = event.get("uuid") or event.get("id")
                if not event_uuid:
                    continue
                previous = events_by_uuid.get(str(event_uuid))
                if previous is None or (event.get("updated_at") or 0) >= (previous.get("updated_at") or 0):
                    events_by_uuid[str(event_uuid)] = event
            if not response.get("chunk"):
                break
            next_cursor = response.get("since")
            if not isinstance(next_cursor, int) or next_cursor in seen_cursors:
                raise TimeTreeError("TimeTree 事件同步游標無效或重複。")
            seen_cursors.add(next_cursor)
            cursor = next_cursor
        else:
            raise TimeTreeError(f"TimeTree 事件超過 {MAX_EVENT_PAGES} 批，已停止同步。")

        now_ms = time.time_ns() // 1_000_000
        if start_after is None and start_before is None and not (query or "").strip():
            start_after = now_ms
        needle = (query or "").strip().casefold()
        matched = []
        for event in events_by_uuid.values():
            start_at = event.get("start_at")
            if event.get("deactivated_at") or not isinstance(start_at, int):
                continue
            if start_after is not None and start_at < start_after:
                continue
            if start_before is not None and start_at >= start_before:
                continue
            searchable = " ".join(str(event.get(key) or "") for key in ("title", "note", "location"))
            if needle and needle not in searchable.casefold():
                continue
            matched.append({key: event[key] for key in EVENT_FIELDS if key in event})

        matched.sort(key=lambda event: event.get("start_at", 0))
        return {"total": len(matched), "truncated": len(matched) > limit, "events": matched[:limit]}

    def list_event_activities(self, calendar_id: str, event_uuid: str) -> list[dict]:
        self._validate_id(calendar_id, "calendar_id")
        self._validate_id(event_uuid, "event_uuid")
        response = self._request(
            "GET", f"/api/v1/calendar/{calendar_id}/event/{event_uuid}/activities"
        )
        activities = response.get("event_activities") if isinstance(response, dict) else None
        if not isinstance(activities, list):
            raise TimeTreeError("TimeTree 沒有回傳事件活動清單。")
        fields = (
            "id", "event_id", "calendar_id", "type", "author_id", "author_type",
            "editor_id", "attachment", "created_at", "updated_at",
        )
        return [
            {key: activity[key] for key in fields if key in activity}
            for activity in activities
            if isinstance(activity, dict)
        ]

    @staticmethod
    def _validate_id(value: str, name: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise TimeTreeError(f"{name} 格式無效。")
