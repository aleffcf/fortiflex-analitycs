from datetime import date
from unittest.mock import Mock, patch

from django.test import SimpleTestCase, override_settings

from .fortiflex import FortiFlexError, fetch_entitlements


@override_settings(
    FORTIFLEX_API_USERNAME="api-user",
    FORTIFLEX_API_PASSWORD="not-a-real-password",
    FORTIFLEX_ACCOUNT_ID="123456",
    FORTIFLEX_PROGRAM_SERIAL_NUMBER="ELAVMS000000TEST",
)
class FetchEntitlementsTests(SimpleTestCase):
    @patch("dashboard.fortiflex.requests.post")
    def test_authenticates_then_queries_month_points(self, post):
        token_response = Mock()
        token_response.json.return_value = {"access_token": "test-token"}
        points_response = Mock()
        points_response.json.return_value = {
            "status": 0,
            "entitlements": [{"serialNumber": "FGVM-A", "points": "12.5"}],
        }
        post.side_effect = [token_response, points_response]

        result = fetch_entitlements(date(2026, 12, 1), date(2026, 12, 9))

        self.assertEqual(result, [{"serialNumber": "FGVM-A", "points": "12.5"}])
        self.assertEqual(post.call_count, 2)
        token_call, points_call = post.call_args_list
        self.assertEqual(
            token_call.args[0],
            "https://customerapiauth.fortinet.com/api/v1/oauth/token/",
        )
        self.assertEqual(
            token_call.kwargs["json"],
            {
                "username": "api-user",
                "password": "not-a-real-password",
                "client_id": "flexvm",
                "grant_type": "password",
            },
        )
        self.assertEqual(
            points_call.args[0],
            "https://support.fortinet.com/ES/api/fortiflex/v2/entitlements/points",
        )
        self.assertEqual(
            points_call.kwargs["headers"]["Authorization"], "Bearer test-token"
        )
        self.assertEqual(
            points_call.kwargs["json"],
            {
                "accountId": 123456,
                "programSerialNumber": "ELAVMS000000TEST",
                "startDate": "2026-12-01",
                "endDate": "2026-12-09",
            },
        )

    @patch("dashboard.fortiflex.requests.post")
    def test_rejects_api_error_response(self, post):
        token_response = Mock()
        token_response.json.return_value = {"access_token": "test-token"}
        points_response = Mock()
        points_response.json.return_value = {
            "status": 4,
            "message": "Invalid account",
            "entitlements": [],
        }
        post.side_effect = [token_response, points_response]

        with self.assertRaises(FortiFlexError):
            fetch_entitlements(date(2026, 12, 1), date(2026, 12, 9))
