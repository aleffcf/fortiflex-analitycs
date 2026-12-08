from datetime import date
from decimal import Decimal
import calendar

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max, Sum
from django.http import HttpResponseBadRequest
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .fortiflex import FortiFlexError
from .models import MonthlySnapshot
from .services import period_for_month
from .sync import sync_month


def _month_options(today: date) -> list[tuple[str, date]]:
    options = []
    year, month = today.year, today.month
    for _ in range(36):
        value = f"{year:04d}-{month:02d}"
        options.append((value, date(year, month, 1)))
        month -= 1
        if month == 0:
            year -= 1
            month = 12
    return options


def _overview_context(month_value: str, message: str = "", error: bool = False) -> dict:
    today = timezone.localdate()
    start_date, end_date = period_for_month(month_value, today=today)
    account_id = str(getattr(settings, "FORTIFLEX_ACCOUNT_ID", ""))
    program_serial = getattr(settings, "FORTIFLEX_PROGRAM_SERIAL_NUMBER", "")
    snapshot = MonthlySnapshot.objects.filter(
        month=start_date,
        account_id=account_id,
        program_serial_number=program_serial,
    ).first()
    total_points = Decimal("0")
    if snapshot:
        total_points = snapshot.assets.aggregate(total=Sum("points"))["total"] or Decimal("0")
    assets_by_product = {}
    assets_by_client = {}
    assets_by_configuration = {}
    if snapshot:
        for asset in snapshot.assets.all():
            assets_by_product.setdefault(asset.product_name, []).append(asset)
            assets_by_client.setdefault(asset.client_name, []).append(asset)
            assets_by_configuration.setdefault(asset.configuration_name, []).append(asset)
    product_totals = list(
        snapshot.assets.values("product_name").annotate(total=Sum("points")).order_by("product_name")
        if snapshot else []
    )
    for row in product_totals:
        row["entitlements"] = assets_by_product.get(row["product_name"], [])
    client_totals = list(
        snapshot.assets.values("client_name").annotate(total=Sum("points")).order_by("client_name")
        if snapshot else []
    )
    for row in client_totals:
        row["entitlements"] = assets_by_client.get(row["client_name"], [])
    configuration_totals = list(
        snapshot.assets.values("configuration_name").annotate(total=Sum("points"), assets=Count("id")).order_by("-total")
        if snapshot else []
    )
    for row in configuration_totals:
        row["entitlements"] = assets_by_configuration.get(row["configuration_name"], [])

    comparison_months = []
    year, month = today.year, today.month
    for _ in range(3):
        comparison_months.append(date(year, month, 1))
        month -= 1
        if month == 0:
            year -= 1
            month = 12
    comparison_months.reverse()
    snapshots = {
        item.month: item
        for item in MonthlySnapshot.objects.filter(
            month__in=comparison_months,
            account_id=account_id,
            program_serial_number=program_serial,
        )
    }
    products = set()
    totals_by_product_month = {}
    totals_by_month = {}
    projections_by_product = {}
    projection_total = None
    current_month = date(today.year, today.month, 1)
    projection_month = current_month
    for comparison_month in comparison_months:
        month_snapshot = snapshots.get(comparison_month)
        totals_by_month[comparison_month] = None
        if not month_snapshot:
            continue
        month_total = Decimal("0")
        for row in month_snapshot.assets.values("product_name").annotate(total=Sum("points")):
            product_name = row["product_name"]
            products.add(product_name)
            totals_by_product_month[(product_name, comparison_month)] = row["total"] or Decimal("0")
            month_total += row["total"] or Decimal("0")
        totals_by_month[comparison_month] = month_total
        if comparison_month == current_month:
            # FortiFlex can report zero for today until the day is closed.
            latest_daily_date = month_snapshot.assets.filter(
                daily_points__day__lt=today
            ).aggregate(latest=Max("daily_points__day"))["latest"]
            if latest_daily_date:
                days_in_month = calendar.monthrange(current_month.year, current_month.month)[1]
                daily_product_totals = (
                    month_snapshot.assets.filter(daily_points__day=latest_daily_date)
                    .values("product_name")
                    .annotate(total=Sum("daily_points__points"))
                )
                for product_row in daily_product_totals:
                    projections_by_product[product_row["product_name"]] = (
                        (product_row["total"] or Decimal("0")) * days_in_month
                    )
                projection_total = sum(projections_by_product.values(), Decimal("0"))
    comparison_rows = [
        {
            "product_name": product_name,
            "values": [
                totals_by_product_month.get((product_name, comparison_month), Decimal("0"))
                if totals_by_month[comparison_month] is not None else None
                for comparison_month in comparison_months
            ],
            "projection": projections_by_product.get(product_name) if projection_total is not None else None,
        }
        for product_name in sorted(products)
    ]

    return {
        "selected_month": month_value,
        "period_start": start_date,
        "period_end": end_date,
        "snapshot": snapshot,
        "has_snapshot": snapshot is not None,
        "total_points": total_points,
        "asset_count": snapshot.asset_count if snapshot else 0,
        "product_totals": product_totals,
        "client_totals": client_totals,
        "configuration_totals": configuration_totals,
        "client_count": snapshot.assets.exclude(client_name="Cliente não identificado").values("client_name").distinct().count() if snapshot else 0,
        "comparison_months": comparison_months,
        "comparison_rows": comparison_rows,
        "comparison_totals": [totals_by_month[comparison_month] for comparison_month in comparison_months],
        "projection_total": projection_total,
        "projection_month": projection_month,
        "month_options": _month_options(today),
        "message": message,
        "error": error,
    }


@login_required
def dashboard(request):
    today = timezone.localdate()
    month_value = request.GET.get("month") or today.strftime("%Y-%m")
    try:
        context = _overview_context(month_value)
    except ValueError as exc:
        return HttpResponseBadRequest(str(exc))
    return render(request, "dashboard/index.html", context)


@login_required
def overview(request):
    month_value = request.GET.get("month") or timezone.localdate().strftime("%Y-%m")
    try:
        context = _overview_context(month_value)
    except ValueError as exc:
        return HttpResponseBadRequest(str(exc))
    return render(request, "dashboard/_overview.html", context)


@login_required
def entitlements(request):
    today = timezone.localdate()
    month_value = request.GET.get("month") or today.strftime("%Y-%m")
    try:
        context = _overview_context(month_value)
    except ValueError as exc:
        return HttpResponseBadRequest(str(exc))
    elapsed_days = (context["period_end"] - context["period_start"]).days + 1
    days_in_month = calendar.monthrange(context["period_start"].year, context["period_start"].month)[1]
    current_month = context["period_start"].year == today.year and context["period_start"].month == today.month
    assets = list(context["snapshot"].assets.prefetch_related("daily_points").all()) if context["snapshot"] else []
    for asset in assets:
        daily_history = list(asset.daily_points.all())
        asset.daily_history = [record for record in daily_history if record.day < today] if current_month else daily_history
        latest_daily_record = asset.daily_history[-1] if asset.daily_history else None
        asset.daily_consumption = latest_daily_record.points if latest_daily_record else Decimal("0")
        asset.daily_consumption_date = latest_daily_record.day if latest_daily_record else None
        daily_average = asset.points / elapsed_days if elapsed_days else Decimal("0")
        asset.month_expectation = daily_average * days_in_month if current_month else asset.points
    context.update({
        "assets": assets,
        "current_month": current_month,
        "filter_options": {
            "serial": sorted({asset.serial_number for asset in assets}),
            "product": sorted({asset.product_name for asset in assets}),
            "configuration": sorted({asset.configuration_name for asset in assets}),
            "client": sorted({asset.client_name for asset in assets}),
            "status": sorted({asset.status for asset in assets if asset.status}),
        },
    })
    return render(request, "dashboard/entitlements.html", context)


@login_required
@require_POST
def sync_now(request):
    month_value = request.POST.get("month") or timezone.localdate().strftime("%Y-%m")
    try:
        sync_month(month_value)
        context = _overview_context(month_value, message="Coleta concluída.")
    except (ValueError, FortiFlexError) as exc:
        try:
            context = _overview_context(month_value, message=str(exc), error=True)
        except ValueError:
            return HttpResponseBadRequest(str(exc))
    return render(request, "dashboard/_overview.html", context)
