import csv
from decimal import Decimal, InvalidOperation
from django.core.management.base import BaseCommand
from fuel.models import FuelStation
class Command(BaseCommand):
    help = "Import the assessment CSV. Coordinates are intentionally not fabricated."
    def add_arguments(self, parser):
        parser.add_argument("--file", required=True)
    def handle(self, *args, **opts):
        path = opts["file"]
        created = updated = skipped = 0
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            required = {"OPIS Truckstop ID", "Truckstop Name", "Address", "City", "State", "Rack ID", "Retail Price"}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError(f"CSV missing columns: {sorted(required - set(reader.fieldnames or []))}")
            for row in reader:
                state = row["State"].strip().upper()
                # Exclude Canadian provinces and territories; retain US postal abbreviations only.
                if state not in set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()):
                    skipped += 1; continue
                try:
                    price = Decimal(row["Retail Price"])
                    opis = int(row["OPIS Truckstop ID"])
                    rack = int(row["Rack ID"]) if row["Rack ID"].strip() else None
                except (InvalidOperation, ValueError):
                    skipped += 1; continue
                obj, was_created = FuelStation.objects.update_or_create(
                    opis_id=opis, rack_id=rack,
                    defaults={"name": row["Truckstop Name"].strip(), "address": row["Address"].strip(),
                              "city": row["City"].strip(), "state": state, "price_per_gallon": price}
                )
                created += int(was_created); updated += int(not was_created)
        self.stdout.write(self.style.SUCCESS(
            f"Import complete. created={created}, updated={updated}, skipped_non_US_or_invalid={skipped}. "
            "Coordinates remain NULL until geocoded with the Census batch command."
        ))
