import unittest
from unittest.mock import Mock, call

from timetree_mcp.client import TimeTreeClient, TimeTreeError


class EventParticipantTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TimeTreeClient()
        self.client._label_id_for_name = Mock(return_value=9)

    def create_event(self, attendee_user_ids=None) -> dict:
        return self.client.create_event(
            calendar_id="cal_1",
            title="Team meeting",
            start_at=1000,
            start_timezone="Asia/Taipei",
            end_at=2000,
            end_timezone="Asia/Taipei",
            label_name="工作",
            attendee_user_ids=attendee_user_ids,
        )

    def test_list_calendar_members_returns_active_members(self) -> None:
        self.client._request = Mock(
            return_value={
                "calendar_users": [
                    {"user_id": 10, "name": "小嘉", "deactivated_at": None},
                    {"user_id": 11, "name": "離開的成員", "deactivated_at": "2026-01-01"},
                ]
            }
        )

        result = self.client.list_calendar_members("cal_1")

        self.assertEqual(result, [{"user_id": 10, "name": "小嘉"}])
        self.client._request.assert_called_once_with(
            "GET", "/api/v2/calendars/cal_1/users"
        )

    def test_create_event_uses_selected_calendar_members(self) -> None:
        self.client.list_calendar_members = Mock(
            return_value=[{"user_id": 10, "name": "小嘉"}, {"user_id": 11, "name": "yoko"}]
        )
        self.client._request = Mock(return_value=None)

        self.create_event([11, 10, 11])

        body = self.client._request.call_args.kwargs["body"]
        self.assertEqual(body["attendees"], [11, 10])
        self.client._request.assert_called_once_with(
            "POST", "/api/v1/calendar/cal_1/event", body=body
        )

    def test_create_event_rejects_nonmembers_before_writing(self) -> None:
        self.client.list_calendar_members = Mock(
            return_value=[{"user_id": 10, "name": "小嘉"}]
        )
        self.client._request = Mock()

        with self.assertRaises(TimeTreeError):
            self.create_event([99])

        self.client._request.assert_not_called()

    def test_create_event_rejects_invalid_attendee_ids(self) -> None:
        self.client.list_calendar_members = Mock()
        self.client._request = Mock()

        with self.assertRaises(TimeTreeError):
            self.create_event([True])

        self.client.list_calendar_members.assert_not_called()
        self.client._request.assert_not_called()

    def test_create_event_keeps_current_user_as_default(self) -> None:
        self.client._request = Mock(
            side_effect=[{"user": {"id": 7}}, None]
        )

        self.create_event()

        self.assertEqual(
            self.client._request.call_args_list[0], call("GET", "/api/v1/user")
        )
        self.assertEqual(
            self.client._request.call_args_list[1].kwargs["body"]["attendees"],
            [7],
        )


if __name__ == "__main__":
    unittest.main()
