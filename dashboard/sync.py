from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .fortiflex import fetch_asset_details, fetch_entitlements
from .models import AssetConsumption, DailyAssetConsumption, MonthlySnapshot
from .services import aggregate_entitlements, period_for_month


def fetch_daily_points(start_date: date, end_date: date) -> dict[date, dict[str, Decimal]]:
    """Query one calendar day at a time because the points API returns range totals."""
    results = {}
    day = start_date
    while day <= end_date:
        entitlements = fetch_entitlements(day, day)
        results[day] = aggregate_entitlements(entitlements)
        day += timedelta(days=1)
    return results


def sync_month(month_value: str, today: date | None = None) -> MonthlySnapshot:
    """Refresh one month from FortiFlex, replacing its previous local snapshot."""
    start_date, end_date = period_for_month(month_value, today=today)
    account_id = str(settings.FORTIFLEX_ACCOUNT_ID)
    program_serial = settings.FORTIFLEX_PROGRAM_SERIAL_NUMBER
    daily_points = fetch_daily_points(start_date, end_date)
    asset_details = fetch_asset_details()
    points_by_serial: dict[str, Decimal] = {}
    for points_by_day in daily_points.values():
        for serial, points in points_by_day.items():
            points_by_serial[serial] = points_by_serial.get(serial, Decimal("0")) + points

    with transaction.atomic():
        snapshot, _ = MonthlySnapshot.objects.select_for_update().get_or_create(
            month=start_date,
            account_id=account_id,
            program_serial_number=program_serial,
        )
        snapshot.assets.all().delete()
        assets = [
            AssetConsumption(
                    snapshot=snapshot,
                    serial_number=serial,
                    points=points,
                product_name=asset_details.get(serial, {}).get("product_name", "Produto não identificado"),
                configuration_name=asset_details.get(serial, {}).get("configuration_name", "Configuração não identificada"),
                client_name=asset_details.get(serial, {}).get("client_name", "Cliente não identificado"),
                description=asset_details.get(serial, {}).get("description", ""),
                status=asset_details.get(serial, {}).get("status", ""),
                start_date=asset_details.get(serial, {}).get("start_date", ""),
                end_date=asset_details.get(serial, {}).get("end_date", ""),
            )
            for serial, points in points_by_serial.items()
        ]
        AssetConsumption.objects.bulk_create(assets)
        assets_by_serial = {asset.serial_number: asset for asset in assets}
        DailyAssetConsumption.objects.bulk_create(
            [
                DailyAssetConsumption(
                    asset=assets_by_serial[serial], day=day, points=points_by_day.get(serial, Decimal("0"))
                )
                for serial, asset in assets_by_serial.items()
                for day, points_by_day in daily_points.items()
            ]
        )
        snapshot.asset_count = len(points_by_serial)
        snapshot.synced_at = timezone.now()
        snapshot.save(update_fields=("asset_count", "synced_at"))

    return snapshot
