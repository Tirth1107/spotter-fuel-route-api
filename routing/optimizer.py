"""Cheapest refuelling plan along a fixed route (the classic "gas station problem").

Greedy rule, optimal for a single route with a fixed tank:
  at each station, if a cheaper station is reachable on a full tank, buy only
  enough to get there; otherwise fill up and move to the cheapest reachable one.
Driving past a station without buying costs nothing, so passing stations that
are not worth using is free.
"""
from dataclasses import dataclass, field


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


def plan_fuel_stops(stations, total_miles, max_range=500.0, mpg=10.0, start_fuel_miles=None):
    """Return the list of Stops (only where fuel is bought).

    stations: Stations on the route (any order); only those with 0 <= mile <= total_miles are used.
    start_fuel_miles: range already in the tank at the start; defaults to a full tank.
    """
    fuel = max_range if start_fuel_miles is None else min(start_fuel_miles, max_range)
    usable = sorted((s for s in stations if 0 <= s.mile <= total_miles), key=lambda s: (s.mile, s.price))
    stops = []
    pos, i, price_here = 0.0, -1, None  # i=-1: the start, where fuel cannot be bought

    def buy(miles):
        nonlocal fuel
        if miles <= 1e-9:
            return
        gallons = miles / mpg
        stops.append(Stop(usable[i], gallons, gallons * price_here))
        fuel += miles

    while True:
        if total_miles - pos <= fuel + 1e-9:
            return _merge(stops)
        reach = pos + (max_range if price_here is not None else fuel)
        ahead = [j for j in range(i + 1, len(usable)) if usable[j].mile <= reach + 1e-9]
        if not ahead and total_miles > reach:
            raise NoFeasiblePlan(f"no fuel station within {max_range:.0f} miles after mile {pos:.0f}")
        cheaper = next((j for j in ahead if price_here is None or usable[j].price < price_here), None)
        if cheaper is not None:
            target = cheaper
            if price_here is not None:
                buy(usable[target].mile - pos - fuel)
        elif total_miles <= reach:
            buy(total_miles - pos - fuel)
            return _merge(stops)
        else:
            buy(max_range - fuel)
            target = min(ahead, key=lambda j: (usable[j].price, -usable[j].mile))
        fuel -= usable[target].mile - pos
        pos, i, price_here = usable[target].mile, target, usable[target].price


def _merge(stops):
    merged = []
    for s in stops:
        if merged and merged[-1].station is s.station:
            merged[-1].gallons += s.gallons
            merged[-1].cost += s.cost
        else:
            merged.append(s)
    return merged
