from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("dashboard", "0002_assetconsumption_product_name"),
    ]

    operations = [
        migrations.AddField(
            model_name="assetconsumption",
            name="client_name",
            field=models.CharField(default="Cliente não identificado", max_length=160),
        ),
        migrations.AddField(
            model_name="assetconsumption",
            name="description",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="assetconsumption",
            name="status",
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.AddField(
            model_name="assetconsumption",
            name="start_date",
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.AddField(
            model_name="assetconsumption",
            name="end_date",
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.CreateModel(
            name="DailyAssetConsumption",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("day", models.DateField()),
                ("points", models.DecimalField(decimal_places=8, default=0, max_digits=20)),
                ("asset", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="daily_points", to="dashboard.assetconsumption")),
            ],
            options={
                "ordering": ("day",),
                "constraints": [models.UniqueConstraint(fields=("asset", "day"), name="unique_asset_daily_consumption")],
            },
        ),
    ]
