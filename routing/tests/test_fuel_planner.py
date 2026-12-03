import random

from django.test import SimpleTestCase

from routing.fuel_planner import NoRouteFuel, Station, plan_fuel_stops


def cheapest_cost_brute_force(stations, trip_miles, tank_range=500, mpg=10, step=10):
    """Try every fuel level at every station (in 10-mile steps). Slow but obviously correct."""
    levels = tank_range // step
    costs = {levels: 0.0}  # fuel level -> cheapest cost so far; start with a full tank
    position = 0
    for station in sorted(stations, key=lambda s: s.mile) + [Station(trip_miles, 0)]:
        used = (station.mile - position) // step
        costs = {level - used: cost for level, cost in costs.items() if level >= used}
        position = station.mile
        if station.mile == trip_miles:
            break
        after = {}
        for level, cost in costs.items():
            for new_level in range(level, levels + 1):
                total = cost + (new_level - level) * step / mpg * station.price
                after[new_level] = min(after.get(new_level, float("inf")), total)
        costs = after
    return min(costs.values(), default=float("inf"))


class FuelPlannerTests(SimpleTestCase):
    def test_no_stop_when_the_tank_covers_the_trip(self):
        self.assertEqual(plan_fuel_stops([Station(100, 3.0)], trip_miles=400), [])

    def test_buys_just_enough_to_reach_a_cheaper_station(self):
        stops = plan_fuel_stops([Station(400, 4.0), Station(600, 3.0)], trip_miles=900)
        self.assertEqual([(s.station.price, s.gallons) for s in stops], [(4.0, 10), (3.0, 30)])

    def test_fills_up_at_a_cheap_station(self):
        stops = plan_fuel_stops([Station(450, 2.0), Station(700, 5.0), Station(900, 5.0)], trip_miles=1300)
        self.assertEqual(stops[0].gallons, 45)
        self.assertAlmostEqual(sum(s.cost for s in stops), 45 * 2 + 35 * 5)

    def test_stop_cost_skips_tiny_top_ups(self):
        # Arriving empty at the first station, a 1-gallon stop to reach one that is
        # 1 cent cheaper is only worth it when stops are free.
        stations = [Station(100, 3.00), Station(110, 2.99)]
        self.assertEqual(len(plan_fuel_stops(stations, 600, start_fuel=100, stop_cost=0)), 2)
        self.assertEqual(len(plan_fuel_stops(stations, 600, start_fuel=100, stop_cost=15)), 1)

    def test_gap_longer_than_the_tank_range(self):
        with self.assertRaises(NoRouteFuel):
            plan_fuel_stops([Station(300, 3.0)], trip_miles=1200)

    def test_matches_brute_force_on_random_trips(self):
        rng = random.Random(1)
        for _ in range(150):
            trip_miles = rng.choice([700, 1200, 2000, 2800])
            stations = [
                Station(rng.randrange(0, trip_miles, 10), round(rng.uniform(3, 5), 2))
                for _ in range(rng.randint(5, 40))
            ]
            expected = cheapest_cost_brute_force(stations, trip_miles)
            if expected == float("inf"):
                with self.assertRaises(NoRouteFuel):
                    plan_fuel_stops(stations, trip_miles)
            else:
                stops = plan_fuel_stops(stations, trip_miles)
                self.assertAlmostEqual(sum(s.cost for s in stops), expected, places=6)
