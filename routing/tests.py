from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, SimpleTestCase, override_settings

from .geo import LocationError, normalize_place, resolve_location
from .models import FuelStation
from .optimizer import NoFeasiblePlan, Station, plan_fuel_stops
from .stations import station_index


def brute_force_cost(stations, total, max_range=500, mpg=10, start=500, step=10):
    """Exact DP over fuel levels in `step`-mile units, to check the greedy plan."""
    pts = sorted(stations, key=lambda s: s.mile)
    levels = int(max_range // step)
    inf = float("inf")
    best = {int(start // step): 0.0}
    pos = 0.0
    for s in pts + [Station(total, 0)]:
        need = int(round((s.mile - pos) / step))
        best = {f - need: c for f, c in best.items() if f >= need}
        pos = s.mile
        if s.mile >= total:
            break
        nxt = {}
        for f, c in best.items():
            for g in range(f, levels + 1):
                cost = c + (g - f) * step / mpg * s.price
                if cost < nxt.get(g, inf):
                    nxt[g] = cost
        best = nxt
    return min(best.values()) if best else inf


class OptimizerTests(SimpleTestCase):
    def test_short_trip_needs_no_stop(self):
        self.assertEqual(plan_fuel_stops([Station(100, 3.0)], 400), [])

    def test_buys_only_what_is_needed_before_cheaper_station(self):
        stations = [Station(400, 4.0), Station(600, 3.0)]
        stops = plan_fuel_stops(stations, 900, start_fuel_miles=500)
        self.assertEqual([s.station.price for s in stops], [4.0, 3.0])
        self.assertAlmostEqual(stops[0].gallons, 10.0)   # 100 miles to reach the cheaper one
        self.assertAlmostEqual(stops[1].gallons, 30.0)   # 300 miles to the finish, arriving empty

    def test_fills_up_at_cheap_station(self):
        stations = [Station(450, 2.0), Station(700, 5.0), Station(900, 5.0)]
        stops = plan_fuel_stops(stations, 1300)
        self.assertEqual(stops[0].station.price, 2.0)
        self.assertAlmostEqual(stops[0].gallons, 45.0)    # full tank
        # then the cheapest of the two $5 stations further on, topping up 350 miles
        self.assertAlmostEqual(sum(s.cost for s in stops), 45 * 2 + 35 * 5)

    def test_stop_cost_avoids_tiny_top_ups(self):
        # Arriving empty at A, a 1-gallon top-up to reach the 1-cent-cheaper B is only
        # worth it when stops are free.
        stations = [Station(100, 3.00), Station(110, 2.99)]
        self.assertEqual(len(plan_fuel_stops(stations, 600, start_fuel_miles=100, stop_cost=0)), 2)
        self.assertEqual(len(plan_fuel_stops(stations, 600, start_fuel_miles=100, stop_cost=15)), 1)

    def test_gap_longer_than_range_is_reported(self):
        with self.assertRaises(NoFeasiblePlan):
            plan_fuel_stops([Station(300, 3.0)], 1200)

    def test_matches_exact_dp_on_random_routes(self):
        import random
        rng = random.Random(7)
        for _ in range(150):
            total = rng.choice([700, 1200, 2000, 2800])
            stations = [Station(rng.randrange(0, total, 10), round(rng.uniform(3, 5), 2))
                        for _ in range(rng.randint(5, 40))]
            try:
                stops = plan_fuel_stops(stations, total)
            except NoFeasiblePlan:
                self.assertEqual(brute_force_cost(stations, total), float("inf"))
                continue
            self.assertAlmostEqual(sum(s.cost for s in stops), brute_force_cost(stations, total), places=6)


class GeoTests(SimpleTestCase):
    def test_normalize(self):
        self.assertEqual(normalize_place("St. Louis city"), "saint louis")
        self.assertEqual(normalize_place("Big Cabin town"), "big cabin")

    def test_resolve_city_and_latlon(self):
        lat, lon, _ = resolve_location("Chicago, IL")
        self.assertAlmostEqual(lat, 41.8, delta=0.3)
        self.assertEqual(resolve_location("40.7,-74.0")[:2], (40.7, -74.0))
        self.assertAlmostEqual(resolve_location("Dallas, Texas")[0], 32.8, delta=0.3)

    def test_rejects_bad_input(self):
        for bad in ["", "Chicago", "Nowhereville, ZZ", "51.5,-0.1"]:
            with self.assertRaises(LocationError):
                resolve_location(bad)


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "t"}})
class ApiTests(TestCase):
    def setUp(self):
        cache.clear()
        station_index.cache_clear()
        # A straight east-west line along lat 40, 0 -> ~1000 miles.
        for i, (lon, price) in enumerate([(-99.0, 3.9), (-95.5, 3.1), (-93.0, 3.6), (-90.0, 3.2), (-86.0, 3.5)]):
            FuelStation.objects.create(opis_id=i, name=f"S{i}", address="I-80", city="X", state="NE",
                                       price=Decimal(str(price)), lat=40.0, lon=lon)

    def tearDown(self):
        station_index.cache_clear()

    def fake_route(self, start, finish):
        coords = [(-100.0 + k * 0.05, 40.0) for k in range(int(20 / 0.05) + 1)]  # lon -100 .. -80
        return {"coords": coords, "miles": 1059.0, "hours": 15.0}

    def test_route_endpoint(self):
        with mock.patch("routing.views.fetch_route", side_effect=self.fake_route) as m:
            r = self.client.get("/api/route/", {"start": "40,-100", "finish": "40,-80"})
            r2 = self.client.get("/api/route/", {"start": "40,-100", "finish": "40,-80"})
        self.assertEqual(r.status_code, 200, r.content)
        body = r.json()
        self.assertEqual(m.call_count, 1)                 # second request served from cache
        self.assertTrue(r2.json()["cached"])
        self.assertGreaterEqual(len(body["fuel_stops"]), 1)
        self.assertGreater(body["total_fuel_cost"], 0)
        self.assertEqual(body["route"]["type"], "LineString")
        self.assertIn("/api/route/map/", body["map_url"])

    def test_map_page(self):
        with mock.patch("routing.views.fetch_route", side_effect=self.fake_route):
            r = self.client.get("/api/route/map/", {"start": "40,-100", "finish": "40,-80"})
        self.assertContains(r, "Fuel stops")

    def test_bad_location_is_400(self):
        r = self.client.get("/api/route/", {"start": "Paris, France", "finish": "40,-80"})
        self.assertEqual(r.status_code, 400)
