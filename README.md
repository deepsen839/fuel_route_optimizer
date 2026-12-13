# Fuel Route Optimizer (Docker + Django REST Framework)

A Dockerized Django API that requests one OSRM driving route, finds fuel stations near that route from the supplied assessment CSV, and recommends cost-aware fuel stops.

## Stack
- Django 6.1.4 + Django REST Framework
- PostgreSQL/PostGIS container (station coordinates are stored as numeric lat/lon and indexed; PostGIS is available for future spatial indexing)
- OSRM public routing demo (one route request per API call)
- US Census Geocoder batch endpoint for one-time station geocoding
- Leaflet + OpenStreetMap for the browser map

## Dataset observations
The supplied file has 8,151 rows and seven columns:
`OPIS Truckstop ID`, `Truckstop Name`, `Address`, `City`, `State`, `Rack ID`, `Retail Price`.
It has no latitude/longitude or ZIP fields. It includes US states and Canadian province/territory codes. Import excludes non-US state codes. There are repeated OPIS IDs, so the database key uses `(OPIS ID, Rack ID)`.

**Do not pretend the input CSV contains coordinates.** The geocoding command submits the station list to the US Census batch geocoder once. Its input address is the source's highway/exit description plus city/state. Some truck stops may not match because the source has no street number or ZIP and highway-exit descriptions are not conventional street addresses. The API reports the geocoded count and only uses matched stations. Check the match rate before relying on recommendations.

## Start with Docker

```bash
cp .env.example .env
# Change SECRET_KEY and POSTGRES_PASSWORD in .env for non-local use.
mkdir -p data
cp /path/to/fuel-prices-for-be-assessment.csv data/
docker compose up --build -d
docker compose logs -f web
```

The web container runs migrations, imports US fuel records idempotently, then starts Gunicorn.

One-time station geocoding (after the containers are healthy):

```bash
docker compose exec web python manage.py geocode_stations
```

This makes one Census batch request for all un-geocoded rows. Review the match/unmatched count. Rerun after fixing unmatched records if you enrich the CSV with proper street addresses and ZIP codes.

Open:
- Map UI: http://localhost:8000/
- Health: http://localhost:8000/health/
- API: `POST http://localhost:8000/api/v1/route/optimize/`

## API request

```json
{
  "start": {"address": "New York, NY, USA"},
  "finish": {"address": "Los Angeles, CA, USA"},
  "vehicle": {
    "max_range_miles": 500,
    "miles_per_gallon": 10,
    "starting_fuel_gallons": 50
  }
}
```

`vehicle` is optional. Defaults are 500 miles, 10 MPG, and a full 50-gallon starting tank.

Example:

```bash
curl -X POST http://localhost:8000/api/v1/route/optimize/ \
  -H 'Content-Type: application/json' \
  -d '{"start":{"address":"New York, NY, USA"},"finish":{"address":"Philadelphia, PA, USA"}}'
```

Response contains route GeoJSON, road distance, selected stops, fuel purchases, price/gallon, per-stop costs, total fuel consumed, route purchases, and external-call counts.

## Fuel cost semantics (important)
The request assumes the vehicle starts with 50 gallons (500-mile range). `fuel_cost_on_route_usd` sums purchases made at recommended stops. It **does not include the cost of the starting tank**, because the source provides no starting fuel price. `fuel_consumed_gallons` is total trip consumption (route miles / MPG). This avoids silently inventing the initial fill-up price.

## Optimization and limitations
- Candidate stations are projected onto the full OSRM route using Shapely/pyproj and filtered to an 8 km route corridor.
- The stop planner uses the classic cheaper-next-station policy: if a lower-price station is reachable within one tank, buy only enough to reach it; otherwise buy enough to extend range toward the next safe stop.
- Starting fuel is assumed full by default. The algorithm only uses geocoded stations.
- If there is no reachable station within the remaining range, API returns 422 instead of inventing a stop.
- The public OSRM demo and public Nominatim geocoder are community services, not production SLAs. For this implementation, geocoding is performed twice per request for endpoints and route calculation once. Station geocoding is a separate one-time batch operation.
- For production: self-host OSRM, use a reliable geocoding provider or pre-geocode/enrich the dataset, persist route cache, add auth/monitoring, and run tests against a fully geocoded fixture.

## Development commands

```bash
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py check
docker compose exec web python manage.py test
docker compose down
```

## Note on “optimal”
The fueling strategy is cost-aware and uses a standard greedy cheaper-station policy under a full-tank starting assumption. A rigorous global optimum with arbitrary initial fuel, station availability, fuel grade, detours, and purchase constraints should be validated with a continuous-state shortest-path/linear-programming model. The API does not claim a mathematical guarantee beyond its stated assumptions.
