import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

from app.services.calendar_service import _calendar_client, calendar_status


class CalendarServiceTests(unittest.TestCase):
    def setUp(self):
        _calendar_client.cache_clear()

    def tearDown(self):
        _calendar_client.cache_clear()

    def test_json_credentials_configure_calendar_without_a_file(self):
        with patch.dict(
            os.environ,
            {
                "GOOGLE_CALENDAR_CREDENTIALS_JSON": '{"type":"service_account"}',
                "GOOGLE_CALENDAR_ID": "clinic-calendar",
            },
            clear=True,
        ):
            status = calendar_status()

        self.assertTrue(status["configured"])
        self.assertEqual(status["mode"], "GOOGLE_CALENDAR")

    def test_calendar_needs_a_calendar_id(self):
        with patch.dict(
            os.environ,
            {"GOOGLE_CALENDAR_CREDENTIALS_JSON": '{"type":"service_account"}'},
            clear=True,
        ):
            status = calendar_status()

        self.assertFalse(status["configured"])
        self.assertEqual(status["mode"], "LOCAL_DATABASE")

    def test_calendar_client_loads_json_credentials(self):
        from_service_account_info = Mock(return_value="credentials")
        build = Mock(return_value="calendar-client")
        credentials = types.SimpleNamespace(
            from_service_account_info=from_service_account_info,
            from_service_account_file=Mock(),
        )
        service_account = types.ModuleType("google.oauth2.service_account")
        service_account.Credentials = credentials
        oauth2 = types.ModuleType("google.oauth2")
        oauth2.__path__ = []
        oauth2.service_account = service_account
        google = types.ModuleType("google")
        google.__path__ = []
        google.oauth2 = oauth2
        discovery = types.ModuleType("googleapiclient.discovery")
        discovery.build = build
        googleapiclient = types.ModuleType("googleapiclient")
        googleapiclient.__path__ = []
        googleapiclient.discovery = discovery

        with (
            patch.dict(
                os.environ,
                {
                    "GOOGLE_CALENDAR_CREDENTIALS_JSON": '{"type":"service_account"}',
                    "GOOGLE_CALENDAR_ID": "clinic-calendar",
                },
                clear=True,
            ),
            patch.dict(
                sys.modules,
                {
                    "google": google,
                    "google.oauth2": oauth2,
                    "google.oauth2.service_account": service_account,
                    "googleapiclient": googleapiclient,
                    "googleapiclient.discovery": discovery,
                },
            ),
        ):
            client = _calendar_client()

        self.assertEqual(client, "calendar-client")
        from_service_account_info.assert_called_once_with(
            {"type": "service_account"},
            scopes=["https://www.googleapis.com/auth/calendar"],
        )
        build.assert_called_once_with(
            "calendar",
            "v3",
            credentials="credentials",
            cache_discovery=False,
        )


if __name__ == "__main__":
    unittest.main()
