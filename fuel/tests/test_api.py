from unittest.mock import patch
from django.test import TestCase
from rest_framework.test import APIClient
from fuel.models import FuelStation

class HealthTests(TestCase):
    def test_health(self):
        from django.test import Client
        response = Client().get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

class OptimizeApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        FuelStation.objects.create(
            opis_id=100, rack_id=10, name="Test Truck Stop", address="I-80 EXIT 10",
            city="Test City", state="PA", price_per_gallon="3.25",
            latitude=40.0, longitude=-75.0, geocoded=True
        )

    @patch("fuel.views.optimize_fuel")
    @patch("fuel.views.get_route")
    @patch("fuel.views.geocode_address")
    def test_route_response_shape(self, geocode, route, optimizer):
        geocode.side_effect = [(40.0, -74.0, "Start"), (41.0, -75.0, "Finish")]
        route.return_value = {
            "distance_miles": 100.0, "duration_seconds": 3600,
            "geometry": {"type": "LineString", "coordinates": [[-74.0, 40.0], [-75.0, 41.0]]}
        }
        optimizer.return_value = {
            "stops": [], "fuel_consumed_gallons": 10.0,
            "fuel_purchased_on_route_gallons": 0.0, "fuel_cost_on_route_usd": 0.0,
            "initial_fuel_gallons_assumed": 50.0, "initial_tank_cost_included": False,
            "note": "Starting fuel cost excluded."
        }
        response = self.client.post("/api/v1/route/optimize/", {
            "start": {"address": "New York, NY, USA"},
            "finish": {"address": "Philadelphia, PA, USA"}
        }, format="json")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["route"]["distance_miles"], 100.0)
        self.assertIn("fuel_stops", body)
        self.assertEqual(geocode.call_count, 2)
        self.assertEqual(route.call_count, 1)
