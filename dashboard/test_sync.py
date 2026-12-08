from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings

from .models import AssetConsumption, MonthlySnapshot
from .sync import sync_month


@override_settings(
    FORTIFLEX_ACCOUNT_ID="123456",
    FORTIFLEX_PROGRAM_SERIAL_NUMBER="ELAVMS000000TEST",
)
class SyncMonthTests(TestCase):
    @patch("dashboard.sync.fetch_daily_points")
    @patch("dashboard.sync.fetch_asset_details", return_value={})
    def test_saves_per_asset_monthly_usage(self, asset_details, fetch):
        fetch.return_value = {
            date(2026, 12, 1): {"FGVM-A": Decimal("1.25"), "FGVM-B": Decimal("2.5")},
        }

        snapshot = sync_month("2026-12", today=date(2026, 12, 9))

        self.assertEqual(snapshot.month, date(2026, 12, 1))
        self.assertEqual(snapshot.asset_count, 2)
        self.assertEqual(
            sum(
                AssetConsumption.objects.filter(snapshot=snapshot).values_list(
                    "points", flat=True
                ),
                Decimal("0"),
            ),
            Decimal("3.75"),
        )
        self.assertEqual(snapshot.assets.get(serial_number="FGVM-A").daily_points.get().points, Decimal("1.25"))

    @patch("dashboard.sync.fetch_daily_points")
    @patch("dashboard.sync.fetch_asset_details", return_value={})
    def test_replaces_previous_snapshot_rows_on_refresh(self, asset_details, fetch):
        fetch.side_effect = [
            {date(2026, 11, 1): {"FGVM-A": Decimal("10")}},
            {date(2026, 11, 1): {"FGVM-A": Decimal("12")}},
        ]

        first = sync_month("2026-11", today=date(2026, 12, 9))
        second = sync_month("2026-11", today=date(2026, 12, 9))

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(AssetConsumption.objects.filter(snapshot=second).count(), 1)
        self.assertEqual(
            AssetConsumption.objects.get(snapshot=second, serial_number="FGVM-A").points,
            Decimal("12"),
        )
        self.assertEqual(MonthlySnapshot.objects.count(), 1)
