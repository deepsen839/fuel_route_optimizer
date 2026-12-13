from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from .serializers import OptimizeRouteSerializer
from .services.geocoding import geocode_address, GeocodingError
from .services.osrm import get_route, RoutingError
from .services.optimizer import optimize_fuel
from .models import FuelStation
def health(request):
    return JsonResponse({"status": "ok", "service": "fuel-route-optimizer"})
def map_page(request):
    return render(request, "map.html")
@api_view(["POST"])
def optimize_route(request):
    serializer = OptimizeRouteSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    vehicle = data.get("vehicle", {})
    max_range = float(vehicle.get("max_range_miles", 500))
    mpg = float(vehicle.get("miles_per_gallon", 10))
    starting_gallons = float(vehicle.get("starting_fuel_gallons", 50))
    try:
        start_lat, start_lon, start_label = geocode_address(data["start"]["address"])
        end_lat, end_lon, end_label = geocode_address(data["finish"]["address"])
        route = get_route((start_lat, start_lon), (end_lat, end_lon))
        result = optimize_fuel(route["geometry"], route["distance_miles"], max_range, mpg, starting_gallons)
    except (GeocodingError, RoutingError, ValueError) as exc:
        return Response({"status": "error", "detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    return Response({
        "status": "success",
        "route": {"start": start_label, "finish": end_label,
                  "distance_miles": round(route["distance_miles"], 2),
                  "duration_seconds": round(route["duration_seconds"]),
                  "geometry": route["geometry"]},
        "vehicle": {"max_range_miles": max_range, "miles_per_gallon": mpg,
                    "tank_capacity_gallons": max_range / mpg},
        "fuel_stops": result["stops"],
        "fuel_summary": {k: v for k, v in result.items() if k != "stops"},
        "data_quality": {
            "total_station_records": FuelStation.objects.count(),
            "geocoded_station_records": FuelStation.objects.filter(geocoded=True).count(),
            "station_corridor_km": settings.STATION_ROUTE_CORRIDOR_KM
        },
        "external_calls": {"geocoding": 2, "routing": 1, "station_lookup": 0}
    })
