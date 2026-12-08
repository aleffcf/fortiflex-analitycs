from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("dashboard", "0003_asset_client_and_daily_consumption")]

    operations = [
        migrations.AddField(
            model_name="assetconsumption",
            name="configuration_name",
            field=models.CharField(default="Configuração não identificada", max_length=160),
        ),
    ]
