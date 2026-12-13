# Generated initial migration.
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="FuelStation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("opis_id", models.BigIntegerField(db_index=True)),
                ("name", models.CharField(max_length=255)),
                ("address", models.CharField(max_length=500)),
                ("city", models.CharField(max_length=120)),
                ("state", models.CharField(db_index=True, max_length=8)),
                ("rack_id", models.IntegerField(blank=True, null=True)),
                ("price_per_gallon", models.DecimalField(decimal_places=4, max_digits=8)),
                ("latitude", models.FloatField(blank=True, null=True)),
                ("longitude", models.FloatField(blank=True, null=True)),
                ("geocoded", models.BooleanField(db_index=True, default=False)),
                ("geocode_quality", models.CharField(blank=True, max_length=32)),
                ("source_updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "indexes": [
                    models.Index(fields=["state", "geocoded"], name="fuel_fuelsta_state_96d0c8_idx"),
                    models.Index(fields=["price_per_gallon"], name="fuel_fuelsta_price_p_1c5c7e_idx"),
                ],
                "constraints": [
                    models.UniqueConstraint(fields=("opis_id", "rack_id"), name="uniq_opis_rack")
                ],
            },
        )
    ]
