import requests
from django.conf import settings
class RoutingError(Exception): pass
def get_route(start, finish):
    # OSRM expects lon,lat; a single route request returns distance and GeoJSON geometry.
    coords = f"{start[1]},{start[0]};{finish[1]},{finish[0]}"
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coords}"
    try:
        r = requests.get(url, params={"overview": "full", "geometries": "geojson", "steps": "false"}, timeout=35)
        r.raise_for_status()
        payload = r.json()
    except requests.RequestException as exc:
        raise RoutingError(f"Routing provider request failed: {exc}") from exc
    if payload.get("code") != "Ok" or not payload.get("routes"):
        raise RoutingError(f"OSRM could not build route: {payload.get('code', 'unknown error')}")
    route = payload["routes"][0]
    return {"distance_miles": route["distance"] / 1609.344, "duration_seconds": route["duration"],
            "geometry": route["geometry"]}
