from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings

from .models import AssetConsumption, MonthlySnapshot


@override_settings(
    FORTIFLEX_ACCOUNT_ID="123456",
    FORTIFLEX_PROGRAM_SERIAL_NUMBER="ELAVMS000000TEST",
)
class DashboardViewTests(TestCase):
    def test_month_view_shows_total_for_selected_period(self):
        snapshot = MonthlySnapshot.objects.create(
            month=date(2026, 11, 1),
            account_id="123456",
            program_serial_number="ELAVMS000000TEST",
            asset_count=2,
        )
        AssetConsumption.objects.create(
            snapshot=snapshot, serial_number="FGVM-A", points=Decimal("12.5")
        )
        AssetConsumption.objects.create(
            snapshot=snapshot, serial_number="FGVM-B", points=Decimal("0.75")
        )

        response = self.client.get("/", {"month": "2026-11"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_points"], Decimal("13.25"))
        self.assertEqual(response.context["selected_month"], "2026-11")
        self.assertTrue(response.context["has_snapshot"])

    def test_unknown_month_shows_no_data_instead_of_fabricating_zero(self):
        response = self.client.get("/", {"month": "2026-10"})

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["has_snapshot"])
        self.assertContains(response, "Ainda não há coleta para este mês")

    def test_future_month_is_rejected(self):
        response = self.client.get("/", {"month": "2027-01"})

        self.assertEqual(response.status_code, 400)

    @patch("dashboard.views.sync_month")
    def test_manual_sync_refreshes_the_selected_month(self, sync):
        sync.return_value = MonthlySnapshot(
            month=date(2026, 11, 1),
            account_id="123456",
            program_serial_number="ELAVMS000000TEST",
            asset_count=0,
        )

        response = self.client.post("/sync/", {"month": "2026-11"})

        self.assertEqual(response.status_code, 200)
        sync.assert_called_once_with("2026-11")
        self.assertContains(response, "Coleta concluída")
