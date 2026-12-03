"""Cheapest refuelling plan along a fixed route.

Dynamic programming over (station, miles of fuel in the tank), in 1-mile units:
at every station the truck either drives past or stops and fills to any level.
Each stop can carry a fixed `stop_cost` (the time a stop takes, in dollars), so the
plan does not make a 1-gallon stop to save a fraction of a cent. With stop_cost=0
it is the strictly cheapest plan.

Buying from level f to level g costs (g - f) * c, so the best way to reach g is
min_f(best[f] - f*c) + g*c: a running minimum, which makes each station O(range).
"""
import math
from dataclasses import dataclass, field

INF = math.inf


@dataclass
class Station:
    mile: float  # distance along the route from the start
    price: float  # USD per gallon
    info: dict = field(default_factory=dict)


@dataclass
class Stop:
    station: Station
    gallons: float
    cost: float


class NoFeasiblePlan(ValueError):
    pass


def plan_fuel_stops(stations, total_miles, max_range=500.0, mpg=10.0, start_fuel_miles=None, stop_cost=0.0):
    """Return the Stops where fuel is bought, in route order.

    stations: Stations on the route (any order); only those with 0 <= mile <= total_miles are used.
    start_fuel_miles: range already in the tank at the start; defaults to a full tank.
    stop_cost: dollars charged per stop when choosing the plan (not added to the fuel cost).
    """
    cap = int(max_range)
    start = cap if start_fuel_miles is None else int(min(start_fuel_miles, max_range))
    pts = sorted((s for s in stations if 0 <= s.mile <= total_miles), key=lambda s: (s.mile, s.price))
    end_mark = round(total_miles)

    best = [INF] * (cap + 1)  # best[f]: cheapest cost so far with f miles of fuel
    best[start] = 0.0
    mark, trail = 0, []  # trail[k] = (leg miles to station k, choice[g] = fuel on arrival)
    for s in pts:
        leg = max(0, round(s.mile) - mark)
        mark += leg
        arrive = best[leg:] + [INF] * leg  # drive: f -> f - leg
        per_mile = s.price / mpg
        after, choice = arrive[:], list(range(cap + 1))
        run, run_f = INF, -1  # running min of arrive[f] - f*per_mile over f < g
        for g in range(cap + 1):
            if g and arrive[g - 1] - (g - 1) * per_mile < run:
                run, run_f = arrive[g - 1] - (g - 1) * per_mile, g - 1
            buy = run + g * per_mile + stop_cost
            if buy < after[g] - 1e-9:
                after[g], choice[g] = buy, run_f
        best = after
        trail.append((leg, choice))

    last_leg = max(0, end_mark - mark)
    if last_leg > cap or min(best[last_leg:], default=INF) == INF:
        raise NoFeasiblePlan(f"no plan: a gap between fuel stations is longer than {cap} miles")
    level = min(range(last_leg, cap + 1), key=lambda f: (best[f], f))

    stops = []
    for s, (leg, choice) in zip(reversed(pts), reversed(trail)):
        arrived = choice[level]
        if arrived < level:
            gallons = (level - arrived) / mpg
            stops.append(Stop(s, gallons, gallons * s.price))
        level = arrived + leg
    stops.reverse()
    return stops
