from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from routing.models import FuelStation
from routing.stations import stations_by_cell


def fake_route(start, finish):
    # A straight road along latitude 40 from longitude -100 to -80 (about 1,060 miles).
    points = [[-100 + i * 0.05, 40.0] for i in range(401)]
    return {"points": points, "miles": 1059.0, "hours": 15.0}


class RouteApiTests(TestCase):
    def setUp(self):
        cache.clear()
        stations_by_cell.cache_clear()
        for i, (lon, price) in enumerate(
            [(-99, "3.9"), (-95.5, "3.1"), (-93, "3.6"), (-90, "3.2"), (-86, "3.5")]
        ):
            FuelStation.objects.create(
                opis_id=i,
                name=f"Station {i}",
                address="I-80",
                city="Somewhere",
                state="NE",
                price=Decimal(price),
                lat=40.0,
                lon=lon,
            )

    def tearDown(self):
        stations_by_cell.cache_clear()

    def get_route(self, **params):
        query = {"start": "40,-100", "finish": "40,-80", **params}
        return self.client.get("/api/route/", query)

    @mock.patch("routing.trip.get_route", side_effect=fake_route)
    def test_returns_stops_cost_and_map(self, osrm):
        response = self.get_route()
        self.assertEqual(response.status_code, 200)
        trip = response.json()
        self.assertGreaterEqual(len(trip["fuel_stops"]), 1)
        self.assertEqual(trip["total_fuel_cost"], round(sum(s["cost"] for s in trip["fuel_stops"]), 2))
        self.assertEqual(trip["route"]["type"], "LineString")
        self.assertIn("/api/route/map/", trip["map_url"])

    @mock.patch("routing.trip.get_route", side_effect=fake_route)
    def test_same_trip_is_served_from_cache(self, osrm):
        self.get_route()
        second = self.get_route().json()
        self.assertEqual(osrm.call_count, 1)
        self.assertTrue(second["cached"])

    @mock.patch("routing.trip.get_route", side_effect=fake_route)
    def test_map_page(self, osrm):
        response = self.client.get("/api/route/map/", {"start": "40,-100", "finish": "40,-80"})
        self.assertContains(response, "Fuel stops")

    def test_location_outside_the_usa(self):
        response = self.get_route(start="Paris, France")
        self.assertEqual(response.status_code, 400)
        self.assertIn("start", response.json())

    def test_missing_finish(self):
        response = self.client.get("/api/route/", {"start": "40,-100"})
        self.assertEqual(response.status_code, 400)
