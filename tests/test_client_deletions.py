import unittest
from unittest.mock import Mock, patch

from timetree_mcp.client import TimeTreeClient, TimeTreeError


class TimeTreeClientDeletionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TimeTreeClient()

    def prepare_calendar_deletion(self):
        self.client.list_calendars = Mock(
            return_value=[{"id": "cal_1", "name": "旅行規劃"}]
        )
        with patch("timetree_mcp.client.secrets.token_urlsafe", return_value="token"):
            return self.client.prepare_calendar_deletion("cal_1")

    def test_delete_event_sends_delete_request(self) -> None:
        self.client._request = Mock(return_value=None)

        result = self.client.delete_event("cal_1", "event-1")

        self.assertEqual(result, {"success": True, "event_uuid": "event-1"})
        self.client._request.assert_called_once_with(
            "DELETE", "/api/v1/calendar/cal_1/event/event-1"
        )

    def test_delete_event_rejects_invalid_ids_and_api_errors(self) -> None:
        self.client._request = Mock(return_value={"error": {"code": 1}})

        with self.assertRaises(TimeTreeError):
            self.client.delete_event("cal/1", "event-1")
        with self.assertRaises(TimeTreeError):
            self.client.delete_event("cal_1", "event/1")
        self.client._request.assert_not_called()

        with self.assertRaisesRegex(TimeTreeError, "拒絕"):
            self.client.delete_event("cal_1", "event-1")

    def test_delete_calendar_consumes_confirmation_token_once(self) -> None:
        calendar = {"id": "cal_1", "name": "旅行規劃"}
        self.client.list_calendars = Mock(side_effect=[[calendar], [calendar], []])
        self.client._request = Mock()
        with patch("timetree_mcp.client.secrets.token_urlsafe", return_value="token"):
            prepared = self.client.prepare_calendar_deletion("cal_1")

        result = self.client.delete_calendar("cal_1", prepared["confirmation_token"])

        self.assertEqual(result, {"success": True, "name": "旅行規劃"})
        self.client._request.assert_called_once_with(
            "DELETE", "/api/v1/calendar/cal_1/user"
        )
        with self.assertRaises(TimeTreeError):
            self.client.delete_calendar("cal_1", prepared["confirmation_token"])
        self.client._request.assert_called_once()

    def test_delete_calendar_rejects_confirmation_for_another_calendar(self) -> None:
        prepared = self.prepare_calendar_deletion()
        self.client._request = Mock()

        with self.assertRaises(TimeTreeError):
            self.client.delete_calendar("cal_2", prepared["confirmation_token"])
        self.client._request.assert_not_called()

    def test_delete_calendar_rejects_expired_confirmation(self) -> None:
        self.client.list_calendars = Mock(
            return_value=[{"id": "cal_1", "name": "旅行規劃"}]
        )
        self.client._request = Mock()
        with (
            patch("timetree_mcp.client.secrets.token_urlsafe", return_value="token"),
            patch("timetree_mcp.client.time.monotonic", side_effect=[100.0, 400.0]),
        ):
            prepared = self.client.prepare_calendar_deletion("cal_1")
            with self.assertRaises(TimeTreeError):
                self.client.delete_calendar("cal_1", prepared["confirmation_token"])

        self.client._request.assert_not_called()

    def test_delete_calendar_rejects_changed_calendar_name(self) -> None:
        self.client.list_calendars = Mock(
            side_effect=[
                [{"id": "cal_1", "name": "旅行規劃"}],
                [{"id": "cal_1", "name": "私人行程"}],
            ]
        )
        self.client._request = Mock()
        with patch("timetree_mcp.client.secrets.token_urlsafe", return_value="token"):
            prepared = self.client.prepare_calendar_deletion("cal_1")

        with self.assertRaises(TimeTreeError):
            self.client.delete_calendar("cal_1", prepared["confirmation_token"])
        self.client._request.assert_not_called()

    def test_cancel_calendar_deletion_invalidates_confirmation(self) -> None:
        prepared = self.prepare_calendar_deletion()

        result = self.client.cancel_calendar_deletion(
            "cal_1", prepared["confirmation_token"]
        )

        self.assertEqual(
            result, {"success": True, "cancelled": True, "name": "旅行規劃"}
        )
        with self.assertRaises(TimeTreeError):
            self.client.delete_calendar("cal_1", prepared["confirmation_token"])


if __name__ == "__main__":
    unittest.main()
