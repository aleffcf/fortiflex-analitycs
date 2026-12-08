from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dashboard", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="assetconsumption",
            name="product_name",
            field=models.CharField(default="Produto não identificado", max_length=120),
        ),
    ]
