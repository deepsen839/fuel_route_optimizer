from math import radians, sin, cos, sqrt, atan2
from decimal import Decimal
from shapely.geometry import LineString, Point
from shapely.ops import transform
from pyproj import Transformer
from django.conf import settings
from fuel.models import FuelStation
MILE = 1609.344
def _route_station_candidates(geometry, total_miles):
    # Project route and stations into CONUS Albers (meters) for reliable corridor filtering.
    line_ll = LineString(geometry["coordinates"])
    project = Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True).transform
    line = transform(project, line_ll)
    rows = FuelStation.objects.filter(geocoded=True, latitude__isnull=False, longitude__isnull=False)
    candidates = []
    for s in rows.iterator(chunk_size=2000):
        p = transform(project, Point(s.longitude, s.latitude))
        lateral = line.distance(p) / 1000
        if lateral <= settings.STATION_ROUTE_CORRIDOR_KM:
            along = line.project(p) / MILE
            candidates.append({"station": s, "mile": along, "off_route_km": lateral})
    candidates = [c for c in candidates if c["mile"] < total_miles]
    candidates.sort(key=lambda x: x["mile"])
    # Collapse duplicate records at essentially the same route position, retaining the cheapest.
    collapsed = []
    for c in candidates:
        if c["mile"] < 0.5: continue
        if collapsed and c["mile"] - collapsed[-1]["mile"] < 0.5:
            if c["station"].price_per_gallon < collapsed[-1]["station"].price_per_gallon:
                collapsed[-1] = c
        else:
            collapsed.append(c)
    return collapsed
def optimize_fuel(route_geometry, total_miles, max_range, mpg, starting_gallons):
    stations = _route_station_candidates(route_geometry, total_miles)
    # A station is usable only if it can be reached with the fuel currently in the tank.
    # The greedy optimal policy: if a cheaper station is reachable within full range,
    # buy only enough to reach it; otherwise buy enough to reach the farthest safe point.
    current_mile = 0.0
    fuel = min(starting_gallons, max_range / mpg)
    stops = []
    visited = set()
    while total_miles - current_mile > 1e-6:
        if total_miles - current_mile <= fuel * mpg + 1e-6:
            break
        reachable_limit = current_mile + min(max_range, fuel * mpg)
        reachable = [c for c in stations if current_mile < c["mile"] <= reachable_limit and c["station"].pk not in visited]
        if not reachable:
            # If current fuel cannot reach any candidate, this route segment is infeasible.
            raise ValueError(f"No geocoded fuel station reachable after mile {current_mile:.1f}. "
                             "Increase the station geocoding coverage or route corridor.")
        nxt = reachable[0]
        # Move to earliest station; consume fuel on the way.
        drive = nxt["mile"] - current_mile
        fuel -= drive / mpg
        current_mile = nxt["mile"]
        visited.add(nxt["station"].pk)
        # Check for the next lower-priced station reachable from here with a full tank.
        future = [c for c in stations if current_mile < c["mile"] <= current_mile + max_range
                  and c["station"].pk not in visited]
        cheaper = next((c for c in future if c["station"].price_per_gallon < nxt["station"].price_per_gallon), None)
        target_mile = cheaper["mile"] if cheaper else min(total_miles, current_mile + max_range)
        required_gallons = max(0.0, (target_mile - current_mile) / mpg)
        purchase = max(0.0, required_gallons - fuel)
        purchase = min(purchase, max(0.0, max_range / mpg - fuel))
        if purchase > 1e-6:
            price = float(nxt["station"].price_per_gallon)
            stops.append({
                "station_id": nxt["station"].opis_id, "station_name": nxt["station"].name,
                "address": nxt["station"].address, "city": nxt["station"].city, "state": nxt["station"].state,
                "latitude": nxt["station"].latitude, "longitude": nxt["station"].longitude,
                "route_distance_miles": round(current_mile, 2), "off_route_distance_km": round(nxt["off_route_km"], 2),
                "price_per_gallon": price, "gallons_to_purchase": round(purchase, 3),
                "estimated_cost": round(purchase * price, 2)
            })
            fuel += purchase
        # Ensure we don't loop on a station with zero purchase: fuel remains enough to advance.
        if fuel <= 1e-8 and current_mile < total_miles:
            raise ValueError("Fuel plan became infeasible due to station spacing.")
    gallons_consumed = total_miles / mpg
    purchased = sum(s["gallons_to_purchase"] for s in stops)
    cost = sum(s["estimated_cost"] for s in stops)
    return {"stops": stops, "fuel_consumed_gallons": round(gallons_consumed, 2),
            "fuel_purchased_on_route_gallons": round(purchased, 2),
            "fuel_cost_on_route_usd": round(cost, 2),
            "initial_fuel_gallons_assumed": round(starting_gallons, 2),
            "initial_tank_cost_included": False,
            "note": "Cost includes only fuel purchased at recommended route stops. Starting fuel is assumed already in the tank and its purchase cost is excluded."}
