import requests
from django.conf import settings
class GeocodingError(Exception): pass
def geocode_address(address: str):
    # Nominatim is used only for the two user-supplied endpoints, not for 8k stations.
    url = "https://nominatim.openstreetmap.org/search"
    response = requests.get(url, params={"q": address, "format": "jsonv2", "limit": 1, "countrycodes": "us"},
        headers={"User-Agent": "FuelRouteOptimizer/1.0 (route-planning assignment)"}, timeout=15)
    response.raise_for_status()
    rows = response.json()
    if not rows: raise GeocodingError(f"Could not geocode US location: {address}")
    return float(rows[0]["lat"]), float(rows[0]["lon"]), rows[0].get("display_name", address)
