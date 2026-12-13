
import csv
import io
import time

import requests

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q

from fuel.models import FuelStation


CENSUS_URL = (
    "https://geocoding.geo.census.gov/"
    "geocoder/locations/addressbatch"
)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

ALLOWED_NOMINATIM_RESULTS = {
    ("highway", "motorway_junction"),
    ("highway", "services"),
    ("highway", "rest_area"),
    ("amenity", "fuel"),
}


class Command(BaseCommand):
    help = "Geocode fuel stations using Census and Nominatim."

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch-size",
            type=int,
            default=50,
        )

        parser.add_argument(
            "--nominatim-limit",
            type=int,
            default=50,
        )

        parser.add_argument(
            "--census-only",
            action="store_true",
            help="Disable Nominatim fallback.",
        )

    def handle(self, *args, **options):
        batch_size = options["batch_size"]
        nominatim_limit = options["nominatim_limit"]
        census_only = options["census_only"]

        if not 1 <= batch_size <= 10000:
            self.stderr.write("Batch size must be between 1 and 10000.")
            return

        if nominatim_limit < 0:
            self.stderr.write("Nominatim limit cannot be negative.")
            return

        stations = list(
            FuelStation.objects.filter(
                Q(latitude__isnull=True)
                | Q(longitude__isnull=True)
            ).order_by("pk")
        )

        if not stations:
            self.stdout.write(
                self.style.SUCCESS(
                    "All stations already have coordinates."
                )
            )
            return

        self.stdout.write(
            self.style.SUCCESS(
                f"Starting geocoding for {len(stations)} stations."
            )
        )

        session = requests.Session()

        session.headers.update({
            "User-Agent": getattr(
                settings,
                "GEOCODER_USER_AGENT",
                "FuelRouteOptimizer/1.0 contact: admin@example.com",
            )
        })

        stats = {
            "census_matched": 0,
            "census_unmatched": 0,
            "census_failed": 0,
            "malformed": 0,
            "nominatim_matched": 0,
            "nominatim_unmatched": 0,
            "nominatim_failed": 0,
            "nominatim_attempts": 0,
        }

        fallback_queue = []

        # -----------------------------------------------
        # STEP 1: CENSUS BATCH GEOCODING
        # -----------------------------------------------

        for start in range(0, len(stations), batch_size):
            batch = stations[start:start + batch_size]

            self.stdout.write(
                f"Processing Census batch "
                f"{start // batch_size + 1}: {len(batch)} stations"
            )

            try:
                response_text = self.census_batch(
                    session,
                    batch,
                )

                matched, unmatched, malformed = (
                    self.parse_census_result(response_text)
                )

                stats["malformed"] += malformed

                for station_id, latitude, longitude in matched:
                    self.save_coordinates(
                        station_id,
                        latitude,
                        longitude,
                        "census_match",
                    )

                    stats["census_matched"] += 1

                unmatched_ids = set(unmatched)

                fallback_queue.extend([
                    station
                    for station in batch
                    if station.pk in unmatched_ids
                ])

                stats["census_unmatched"] += len(unmatched_ids)

                self.stdout.write(
                    self.style.SUCCESS(
                        f"Census batch complete: "
                        f"matched={len(matched)}, "
                        f"unmatched={len(unmatched_ids)}, "
                        f"malformed={malformed}"
                    )
                )

            except requests.RequestException as exc:
                stats["census_failed"] += len(batch)

                fallback_queue.extend(batch)

                self.stderr.write(
                    self.style.WARNING(
                        f"Census batch failed: {exc}"
                    )
                )

            # Avoid excessive requests to Census.
            time.sleep(1)

        # -----------------------------------------------
        # STEP 2: DEDUPLICATE FALLBACK QUEUE
        # -----------------------------------------------

        fallback_queue = list({
            station.pk: station
            for station in fallback_queue
        }.values())

        self.stdout.write(
            f"Stations requiring fallback: {len(fallback_queue)}"
        )

        # -----------------------------------------------
        # STEP 3: NOMINATIM FALLBACK
        # -----------------------------------------------

        if census_only or nominatim_limit == 0:
            self.stdout.write(
                "Nominatim fallback disabled."
            )

        else:
            candidates = fallback_queue[:nominatim_limit]

            for station in candidates:
                self.stdout.write(
                    f"Nominatim: {station.pk} | "
                    f"{station.address} | "
                    f"{station.city}, {station.state}"
                )

                stats["nominatim_attempts"] += 1

                try:
                    coordinates = self.nominatim_lookup(
                        session,
                        station,
                    )

                    if coordinates:
                        latitude, longitude = coordinates

                        self.save_coordinates(
                            station.pk,
                            latitude,
                            longitude,
                            "nominatim_reference",
                        )

                        stats["nominatim_matched"] += 1

                        self.stdout.write(
                            self.style.SUCCESS(
                                f"Saved coordinates for station "
                                f"{station.pk}"
                            )
                        )

                    else:
                        stats["nominatim_unmatched"] += 1

                        self.stdout.write(
                            self.style.WARNING(
                                f"No suitable result for station "
                                f"{station.pk}"
                            )
                        )

                except requests.HTTPError as exc:
                    response = getattr(exc, "response", None)

                    if response is not None and response.status_code in (
                        403,
                        429,
                    ):
                        self.stderr.write(
                            self.style.ERROR(
                                "Nominatim returned HTTP "
                                f"{response.status_code}. "
                                "Stopping fallback to respect its policy."
                            )
                        )
                        break

                    stats["nominatim_failed"] += 1
                    self.stderr.write(str(exc))

                except requests.RequestException as exc:
                    stats["nominatim_failed"] += 1
                    self.stderr.write(str(exc))

                except (ValueError, KeyError) as exc:
                    stats["nominatim_failed"] += 1
                    self.stderr.write(str(exc))

                # Public Nominatim usage: maximum one request per second.
                time.sleep(1.1)

        # -----------------------------------------------
        # STEP 4: FINAL REPORT
        # -----------------------------------------------

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS("GEOCODING SUMMARY")
        )

        for key, value in stats.items():
            self.stdout.write(f"{key}: {value}")

        remaining = FuelStation.objects.filter(
            Q(latitude__isnull=True) | Q(longitude__isnull=True)
        ).count()

        self.stdout.write(
            f"Remaining without coordinates: {remaining}"
        )

    # ===================================================
    # CENSUS BATCH REQUEST
    # ===================================================

    def census_batch(self, session, stations):
        buffer = io.StringIO()
        writer = csv.writer(buffer)

        for station in stations:
            writer.writerow([
                station.pk,
                station.address,
                station.city,
                station.state,
                "",
            ])

        files = {
            "addressFile": (
                "stations.csv",
                buffer.getvalue().encode("utf-8"),
                "text/csv",
            )
        }

        data = {
            "benchmark": getattr(
                settings,
                "CENSUS_BENCHMARK",
                "Public_AR_Current",
            )
        }

        last_error = None

        for attempt in range(4):
            try:
                response = session.post(
                    CENSUS_URL,
                    data=data,
                    files=files,
                    timeout=(20, 180),
                )

                if response.status_code in (
                    429,
                    500,
                    502,
                    503,
                    504,
                ):
                    raise requests.HTTPError(
                        f"Census HTTP {response.status_code}",
                        response=response,
                    )

                response.raise_for_status()

                return response.text

            except requests.RequestException as exc:
                last_error = exc

                if attempt < 3:
                    wait = 2 ** (attempt + 1)

                    self.stdout.write(
                        f"Census retry in {wait} seconds: {exc}"
                    )

                    time.sleep(wait)

        raise last_error

    # ===================================================
    # CENSUS RESPONSE PARSER
    # ===================================================


    def parse_census_result(self, response_text):
        matched = []
        unmatched = []
        malformed = 0

        reader = csv.reader(io.StringIO(response_text))

        for row in reader:
            # Ignore empty lines.
            if not row or not any(value.strip() for value in row):
                continue

            # First identify the station ID.
            try:
                station_id = int(row[0].strip())
            except (ValueError, TypeError, IndexError):
                malformed += 1
                continue

            # A valid Census response needs a match-status field.
            if len(row) < 3:
                malformed += 1
                unmatched.append(station_id)
                continue

            status = row[2].strip().lower()

            # No match, tie, or other non-match status:
            # send this station to the fallback queue.
            if status != "match":
                unmatched.append(station_id)
                continue

            # A successful match must contain coordinates.
            if len(row) < 6:
                malformed += 1
                unmatched.append(station_id)
                continue

            try:
                coordinates = row[5].strip()
                longitude_text, latitude_text = coordinates.split(",", 1)

                longitude = float(longitude_text.strip())
                latitude = float(latitude_text.strip())

                if not self.valid_coordinates(latitude, longitude):
                    raise ValueError("Invalid coordinate range")

                matched.append((
                    station_id,
                    latitude,
                    longitude,
                ))

            except (ValueError, IndexError):
                malformed += 1
                unmatched.append(station_id)

        return matched, unmatched, malformed


    # ===================================================
    # NOMINATIM FALLBACK
    # ===================================================

    def nominatim_lookup(self, session, station):
        query = (
            f"{station.address}, "
            f"{station.city}, "
            f"{station.state}, USA"
        )

        response = session.get(
            NOMINATIM_URL,
            params={
                "q": query,
                "format": "jsonv2",
                "limit": 1,
                "countrycodes": "us",
                "addressdetails": 1,
            },
            timeout=(15, 45),
        )

        response.raise_for_status()

        results = response.json()

        if not results:
            return None

        result = results[0]

        address = result.get("address", {})

        if address.get("country_code", "").lower() != "us":
            return None

        feature_type = (
            result.get("class"),
            result.get("type"),
        )

        if feature_type not in ALLOWED_NOMINATIM_RESULTS:
            return None

        latitude = float(result["lat"])
        longitude = float(result["lon"])

        if not self.valid_coordinates(
            latitude,
            longitude,
        ):
            return None

        return latitude, longitude

    # ===================================================
    # COORDINATE VALIDATION
    # ===================================================

    @staticmethod
    def valid_coordinates(latitude, longitude):
        return (
            -90 <= latitude <= 90
            and -180 <= longitude <= 180
            and latitude != 0
            and longitude != 0
        )

    # ===================================================
    # SAFE DATABASE UPDATE
    # ===================================================

    def save_coordinates(
        self,
        station_id,
        latitude,
        longitude,
        quality,
    ):
        # Never overwrite existing coordinates.
        FuelStation.objects.filter(
            pk=station_id,
            latitude__isnull=True,
            longitude__isnull=True,
        ).update(
            latitude=latitude,
            longitude=longitude,
            geocoded=True,
            geocode_quality=quality,
        )
