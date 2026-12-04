import json
import os
import re
import secrets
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
CALENDAR_DELETE_CONFIRMATION_TTL = 300
CALENDAR_PURPOSES = {
    "family", "private", "lover", "work", "friend", "work_schedule",
    "lesson", "school_event", "circle", "hobby", "other",
}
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
        self._pending_calendar_deletions: dict[str, tuple[str, str, float]] = {}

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

    def _request(
        self,
        method: str,
        path: str,
        query: dict | None = None,
        *,
        body: dict | None = None,
    ) -> dict | list | str | None:
        if query:
            path = f"{path}?{urlencode(query)}"
        with self.lock:
            if not self._has_session():
                self._login()
            if method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and not self.csrf_token:
                self._refresh_csrf()
                if not self.csrf_token:
                    raise TimeTreeError("無法取得 TimeTree CSRF token，已停止寫入。")
            try:
                return self._raw_request(method, path, body)
            except _APIError as error:
                if not error.auth_expired:
                    raise
                self._login(force=True)
                if method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and not self.csrf_token:
                    raise TimeTreeError("重新登入後無法取得 TimeTree CSRF token，已停止寫入。")
                return self._raw_request(method, path, body)

    def list_calendars(self) -> list[dict]:
        response = self._request("GET", "/api/v2/calendars")
        calendars = response.get("calendars") if isinstance(response, dict) else None
        if not isinstance(calendars, list):
            raise TimeTreeError("TimeTree 沒有回傳行事曆清單。")
        return [
            {
                key: str(calendar[key]) if key == "id" else calendar[key]
                for key in ("id", "name")
                if key in calendar
            }
            for calendar in calendars
            if isinstance(calendar, dict) and not calendar.get("deactivated_at")
        ]

    def create_calendar(self, name: str, purpose: str = "private") -> dict:
        if (
            not isinstance(name, str)
            or not name.strip()
            or len(name.encode("utf-16-le")) // 2 > 20
        ):
            raise TimeTreeError("行事曆名稱不可空白，且最多 20 個字元。")
        if not isinstance(purpose, str) or purpose not in CALENDAR_PURPOSES:
            raise TimeTreeError("行事曆用途無效；請使用 TimeTree 提供的用途選項。")
        response = self._request(
            "POST", "/api/v2/calendars", body={"name": name, "purpose": purpose}
        )
        calendar = response.get("calendar") if isinstance(response, dict) else None
        if (
            not isinstance(calendar, dict)
            or "id" not in calendar
            or not isinstance(calendar.get("name"), str)
        ):
            raise TimeTreeError("TimeTree 未回傳新增的行事曆資料；請重新列出行事曆確認。")
        calendar_id = calendar["id"]
        if isinstance(calendar_id, bool) or not isinstance(calendar_id, (int, str)):
            raise TimeTreeError("TimeTree 回傳的行事曆 ID 格式無效。")
        calendar_id = str(calendar_id)
        self._validate_id(calendar_id, "calendar_id")
        return {"id": calendar_id, "name": calendar["name"]}

    def prepare_calendar_deletion(self, calendar_id: str) -> dict:
        self._validate_id(calendar_id, "calendar_id")
        calendar = next(
            (
                item
                for item in self.list_calendars()
                if str(item.get("id")) == calendar_id
            ),
            None,
        )
        if calendar is None:
            raise TimeTreeError("找不到指定的行事曆；請重新列出行事曆。")
        name = calendar.get("name")
        if not isinstance(name, str):
            raise TimeTreeError("行事曆名稱無效；請重新列出行事曆。")
        now = time.monotonic()
        with self.lock:
            self._pending_calendar_deletions = {
                token: pending
                for token, pending in self._pending_calendar_deletions.items()
                if pending[2] > now
            }
            confirmation_token = secrets.token_urlsafe(24)
            self._pending_calendar_deletions[confirmation_token] = (
                calendar_id,
                name,
                now + CALENDAR_DELETE_CONFIRMATION_TTL,
            )
        return {
            "calendar_id": calendar_id,
            "calendar_name": name,
            "confirmation_token": confirmation_token,
            "expires_in_seconds": CALENDAR_DELETE_CONFIRMATION_TTL,
        }

    def delete_calendar(self, calendar_id: str, confirmation_token: str) -> dict:
        self._validate_id(calendar_id, "calendar_id")
        if not isinstance(confirmation_token, str) or not confirmation_token:
            raise TimeTreeError("請先準備刪除並傳入有效的一次性確認碼。")
        with self.lock:
            pending = self._pending_calendar_deletions.pop(confirmation_token, None)
        if pending is None or pending[0] != calendar_id or pending[2] <= time.monotonic():
            raise TimeTreeError("刪除確認碼無效、已過期或不屬於此行事曆；請重新準備。")
        calendar = next(
            (
                item
                for item in self.list_calendars()
                if str(item.get("id")) == calendar_id
            ),
            None,
        )
        if calendar is None or calendar.get("name") != pending[1]:
            raise TimeTreeError("行事曆已不存在或名稱已變更；請重新列出並準備刪除。")
        self._request("DELETE", f"/api/v1/calendar/{calendar_id}/user")
        if any(str(item.get("id")) == calendar_id for item in self.list_calendars()):
            raise TimeTreeError("TimeTree 未將此行事曆從目前帳號移除。")
        return {"success": True, "name": pending[1]}

    def cancel_calendar_deletion(
        self, calendar_id: str, confirmation_token: str
    ) -> dict:
        self._validate_id(calendar_id, "calendar_id")
        if not isinstance(confirmation_token, str) or not confirmation_token:
            raise TimeTreeError("請傳入有效的刪除確認碼。")
        with self.lock:
            pending = self._pending_calendar_deletions.get(confirmation_token)
            if pending is None or pending[0] != calendar_id:
                raise TimeTreeError("刪除確認碼無效或不屬於此行事曆。")
            self._pending_calendar_deletions.pop(confirmation_token)
        return {"success": True, "cancelled": True, "name": pending[1]}

    def list_event_labels(self, calendar_id: str) -> list[str]:
        self._validate_id(calendar_id, "calendar_id")
        return [label["name"] for label in self._calendar_labels(calendar_id)]

    def list_calendar_members(self, calendar_id: str) -> list[dict]:
        self._validate_id(calendar_id, "calendar_id")
        response = self._request("GET", f"/api/v2/calendars/{calendar_id}/users")
        members = response.get("calendar_users") if isinstance(response, dict) else None
        if not isinstance(members, list):
            raise TimeTreeError("TimeTree 沒有回傳行事曆成員清單。")
        result = []
        for member in members:
            if not isinstance(member, dict) or member.get("deactivated_at"):
                continue
            user_id = member.get("user_id")
            name = member.get("name")
            if (
                isinstance(user_id, bool)
                or not isinstance(user_id, int)
                or not isinstance(name, str)
                or not name.strip()
            ):
                raise TimeTreeError("TimeTree 回傳的行事曆成員資料格式無效。")
            result.append({"user_id": user_id, "name": name})
        return result

    def _calendar_labels(self, calendar_id: str) -> list[dict]:
        response = self._request("GET", f"/api/v1/calendar/{calendar_id}/labels")
        labels = response.get("calendar_labels") if isinstance(response, dict) else None
        if not isinstance(labels, list):
            raise TimeTreeError("TimeTree 沒有回傳行事曆標籤。")

        result = []
        for label in labels:
            if not isinstance(label, dict) or label.get("deactivated_at"):
                continue
            label_id = label.get("id")
            if isinstance(label_id, bool) or not isinstance(label_id, int):
                continue
            name = label.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            result.append(
                {
                    "id": label_id,
                    "name": name.strip(),
                    "order": label.get("order"),
                }
            )
        result.sort(
            key=lambda label: label["order"]
            if isinstance(label["order"], int) and not isinstance(label["order"], bool)
            else label["id"]
        )
        return result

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
            fields = {key: event[key] for key in EVENT_FIELDS if key in event}
            if fields.get("calendar_id") is not None:
                fields["calendar_id"] = str(fields["calendar_id"])
            matched.append(fields)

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
            {
                key: str(activity[key])
                if key == "calendar_id" and activity[key] is not None
                else activity[key]
                for key in fields
                if key in activity
            }
            for activity in activities
            if isinstance(activity, dict)
        ]

    def create_event(
        self,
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
    ) -> dict:
        self._validate_id(calendar_id, "calendar_id")
        self._validate_event_fields(
            title=title,
            start_at=start_at,
            end_at=end_at,
            start_timezone=start_timezone,
            end_timezone=end_timezone,
            all_day=all_day,
            note=note,
            location=location,
            url=url,
        )
        label_id = self._label_id_for_name(calendar_id, label_name)
        if all_day:
            if start_timezone != "UTC" or end_timezone != "UTC":
                raise TimeTreeError("TimeTree 全天事件使用 UTC 時區。")

        if attendee_user_ids is None:
            user_response = self._request("GET", "/api/v1/user")
            user = user_response.get("user") if isinstance(user_response, dict) else None
            user_id = user.get("id") if isinstance(user, dict) else None
            if isinstance(user_id, bool) or not isinstance(user_id, int):
                raise TimeTreeError("無法取得新增事件所需的目前帳號資料。")
            attendees = [user_id]
        else:
            if not isinstance(attendee_user_ids, list) or any(
                isinstance(user_id, bool) or not isinstance(user_id, int)
                for user_id in attendee_user_ids
            ):
                raise TimeTreeError("參加者必須是行事曆成員的 user_id 清單。")
            member_ids = {
                member["user_id"]
                for member in self.list_calendar_members(calendar_id)
            }
            if any(user_id not in member_ids for user_id in attendee_user_ids):
                raise TimeTreeError("參加者必須是此行事曆的有效成員。")
            attendees = list(dict.fromkeys(attendee_user_ids))

        event = {
            "title": title,
            "start_at": start_at,
            "start_timezone": start_timezone,
            "end_at": end_at,
            "end_timezone": end_timezone,
            "all_day": all_day,
            "label_id": label_id,
            "note": note or "",
            "location": location or "",
            "attendees": attendees,
            "recurrences": [],
            "alerts": [],
            "attachment": {"virtual_user_attendees": []},
            "category": 1,
        }
        if url is not None:
            event["url"] = url
        response = self._request(
            "POST", f"/api/v1/calendar/{calendar_id}/event", body=event
        )
        return self._event_write_result(response)

    def update_event(
        self,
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
    ) -> dict:
        self._validate_id(calendar_id, "calendar_id")
        self._validate_id(event_uuid, "event_uuid")
        event = {
            key: value
            for key, value in {
                "title": title,
                "start_at": start_at,
                "start_timezone": start_timezone,
                "end_at": end_at,
                "end_timezone": end_timezone,
                "all_day": all_day,
                "note": note,
                "location": location,
                "url": url,
            }.items()
            if value is not None
        }
        if not event and label_name is None:
            raise TimeTreeError("至少提供一個要修改的欄位。")
        self._validate_event_fields(**event)
        if label_name is not None:
            event["label_id"] = self._label_id_for_name(calendar_id, label_name)
        if ("start_at" in event) != ("end_at" in event):
            raise TimeTreeError("修改時間時，請同時提供 start_at 和 end_at。")
        if ("start_timezone" in event) != ("end_timezone" in event):
            raise TimeTreeError("修改時區時，請同時提供 start_timezone 和 end_timezone。")
        if event.get("all_day") is True and (
            not all(
                key in event
                for key in (
                    "start_at",
                    "end_at",
                    "start_timezone",
                    "end_timezone",
                )
            )
            or event["start_timezone"] != "UTC"
            or event["end_timezone"] != "UTC"
        ):
            raise TimeTreeError(
                "修改為全天事件時，請同時提供起訖時間及 UTC 時區。"
            )
        response = self._request(
            "PUT",
            f"/api/v1/calendar/{calendar_id}/event/{event_uuid}",
            body=event,
        )
        return self._event_write_result(response)

    def delete_event(self, calendar_id: str, event_uuid: str) -> dict:
        self._validate_id(calendar_id, "calendar_id")
        self._validate_id(event_uuid, "event_uuid")
        response = self._request(
            "DELETE", f"/api/v1/calendar/{calendar_id}/event/{event_uuid}"
        )
        if isinstance(response, dict) and response.get("error"):
            raise TimeTreeError("TimeTree 拒絕了事件刪除要求。")
        return {"success": True, "event_uuid": event_uuid}

    def _label_id_for_name(self, calendar_id: str, label_name: str) -> int:
        if not isinstance(label_name, str) or not label_name.strip():
            raise TimeTreeError("請先列出標籤並傳入使用者選定的標籤名稱。")
        matching = [
            label["id"]
            for label in self._calendar_labels(calendar_id)
            if label["name"].casefold() == label_name.strip().casefold()
        ]
        if len(matching) != 1:
            raise TimeTreeError("標籤名稱不存在或不唯一；請重新列出標籤並詢問使用者。")
        return matching[0]

    @staticmethod
    def _validate_event_fields(**fields: object) -> None:
        title = fields.get("title")
        if title is not None and (not isinstance(title, str) or not title.strip()):
            raise TimeTreeError("title 不可為空。")
        for name in ("start_at", "end_at"):
            value = fields.get(name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                raise TimeTreeError(f"{name} 必須是 Unix 毫秒時間戳。")
        all_day_value = fields.get("all_day")
        if all_day_value is not None and not isinstance(all_day_value, bool):
            raise TimeTreeError("all_day 必須是布林值。")
        start_at = fields.get("start_at")
        end_at = fields.get("end_at")
        if start_at is not None and end_at is not None and (
            start_at > end_at or (start_at == end_at and all_day_value is False)
        ):
            raise TimeTreeError("時間範圍無效；全天事件可使用相同的起訖時間戳。")
        for name in ("start_timezone", "end_timezone"):
            value = fields.get(name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise TimeTreeError(f"{name} 不可為空。")
        for name in ("note", "location", "url"):
            value = fields.get(name)
            if value is not None and not isinstance(value, str):
                raise TimeTreeError(f"{name} 必須是文字。")

    @staticmethod
    def _event_write_result(response: dict | list | str | None) -> dict:
        if isinstance(response, dict):
            if response.get("error"):
                raise TimeTreeError("TimeTree 拒絕了事件寫入要求。")
            event = response.get("event", response)
            if isinstance(event, dict):
                fields = {key: event[key] for key in EVENT_FIELDS if key in event}
                if fields:
                    if fields.get("calendar_id") is not None:
                        fields["calendar_id"] = str(fields["calendar_id"])
                    return {"success": True, "event": fields}
        return {"success": True, "response": response}

    @staticmethod
    def _validate_id(value: str, name: str) -> None:
        if not isinstance(value, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]+", value
        ):
            raise TimeTreeError(f"{name} 格式無效。")
