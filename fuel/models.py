from django.db import models
class FuelStation(models.Model):
    opis_id = models.BigIntegerField(db_index=True)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=500)
    city = models.CharField(max_length=120)
    state = models.CharField(max_length=8, db_index=True)
    rack_id = models.IntegerField(null=True, blank=True)
    price_per_gallon = models.DecimalField(max_digits=8, decimal_places=4)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    geocoded = models.BooleanField(default=False, db_index=True)
    geocode_quality = models.CharField(max_length=32, blank=True)
    source_updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        indexes = [models.Index(fields=["state", "geocoded"]), models.Index(fields=["price_per_gallon"])]
        constraints = [models.UniqueConstraint(fields=["opis_id", "rack_id"], name="uniq_opis_rack")]
    def __str__(self):
        return f"{self.name} ({self.city}, {self.state})"
