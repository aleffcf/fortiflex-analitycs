from datetime import date
from decimal import Decimal

from django.test import SimpleTestCase

from .services import aggregate_entitlements, period_for_month


class AggregateEntitlementsTests(SimpleTestCase):
    def test_aggregates_points_per_asset_without_losing_decimal_precision(self):
        entitlements = [
            {"serialNumber": "FGVM-A", "points": "1.25000000"},
            {"serialNumber": "FGVM-B", "points": "2.00000000"},
            {"serialNumber": "FGVM-A", "points": "0.12500000"},
        ]

        result = aggregate_entitlements(entitlements)

        self.assertEqual(
            result,
            {"FGVM-A": Decimal("1.37500000"), "FGVM-B": Decimal("2.00000000")},
        )

    def test_rejects_entitlement_without_serial_number(self):
        with self.assertRaises(ValueError):
            aggregate_entitlements([{"points": "1"}])


class PeriodForMonthTests(SimpleTestCase):
    def test_current_month_period_ends_on_today(self):
        self.assertEqual(
            period_for_month("2026-12", today=date(2026, 12, 9)),
            (date(2026, 12, 1), date(2026, 12, 9)),
        )

    def test_previous_month_period_is_complete(self):
        self.assertEqual(
            period_for_month("2026-11", today=date(2026, 12, 9)),
            (date(2026, 11, 1), date(2026, 11, 30)),
        )

    def test_rejects_future_month(self):
        with self.assertRaises(ValueError):
            period_for_month("2027-01", today=date(2026, 12, 9))
