from rest_framework import serializers
class LocationSerializer(serializers.Serializer):
    address = serializers.CharField(max_length=300)
class VehicleSerializer(serializers.Serializer):
    max_range_miles = serializers.FloatField(default=500, min_value=1, max_value=5000)
    miles_per_gallon = serializers.FloatField(default=10, min_value=0.1, max_value=200)
    starting_fuel_gallons = serializers.FloatField(default=50, min_value=0, max_value=200)
class OptimizeRouteSerializer(serializers.Serializer):
    start = LocationSerializer()
    finish = LocationSerializer()
    vehicle = VehicleSerializer(required=False)
