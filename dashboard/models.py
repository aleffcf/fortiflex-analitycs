from django.db import models
from django.utils import timezone


class MonthlySnapshot(models.Model):
    month = models.DateField(help_text="First day of the consumption month.")
    account_id = models.CharField(max_length=40)
    program_serial_number = models.CharField(max_length=80)
    synced_at = models.DateTimeField(default=timezone.now)
    asset_count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("month", "account_id", "program_serial_number"),
                name="unique_fortiflex_monthly_snapshot",
            )
        ]
        ordering = ("-month",)

    def __str__(self):
        return f"{self.program_serial_number} — {self.month:%Y-%m}"


class AssetConsumption(models.Model):
    snapshot = models.ForeignKey(
        MonthlySnapshot, on_delete=models.CASCADE, related_name="assets"
    )
    serial_number = models.CharField(max_length=120)
    points = models.DecimalField(max_digits=20, decimal_places=8)
    product_name = models.CharField(max_length=120, default="Produto não identificado")
    configuration_name = models.CharField(max_length=160, default="Configuração não identificada")
    client_name = models.CharField(max_length=160, default="Cliente não identificado")
    description = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=40, blank=True)
    start_date = models.CharField(max_length=40, blank=True)
    end_date = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("snapshot", "serial_number"),
                name="unique_asset_per_snapshot",
            )
        ]
        ordering = ("serial_number",)

    def __str__(self):
        return f"{self.serial_number}: {self.points} points"


class DailyAssetConsumption(models.Model):
    asset = models.ForeignKey(AssetConsumption, on_delete=models.CASCADE, related_name="daily_points")
    day = models.DateField()
    points = models.DecimalField(max_digits=20, decimal_places=8, default=0)

    class Meta:
        ordering = ("day",)
        constraints = [
            models.UniqueConstraint(fields=("asset", "day"), name="unique_asset_daily_consumption")
        ]
