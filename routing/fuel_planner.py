"""
Pick where to fuel up along a route so the trip costs as little as possible.

The tank is tracked in whole miles of range (0..500). Going station by station,
`cost[f]` is the cheapest way to be at the current station with `f` miles of fuel.
At each station the truck either drives past or stops and fills up to any level.

Each stop is also charged `stop_cost` dollars while comparing plans (it is not added
to the fuel bill), so the planner won't stop for one gallon to save a cent.
"""

import math
from dataclasses import dataclass
from typing import Any

INFINITY = math.inf


@dataclass
class Station:
    mile: float  # where the station is along the route
    price: float  # dollars per gallon
    data: Any = None  # the FuelStation it came from


@dataclass
class FuelStop:
    station: Station
    gallons: float

    @property
    def cost(self):
        return self.gallons * self.station.price


class NoRouteFuel(Exception):
    pass


def plan_fuel_stops(stations, trip_miles, tank_range=500, mpg=10, start_fuel=None, stop_cost=0):
    tank_range = int(tank_range)
    start_fuel = tank_range if start_fuel is None else int(start_fuel)
    stations = sorted((s for s in stations if 0 <= s.mile <= trip_miles), key=lambda s: s.mile)

    cost = [INFINITY] * (tank_range + 1)
    cost[start_fuel] = 0
    history = []  # per station: (miles driven to get there, fuel level on arrival for each level on leaving)
    position = 0

    for station in stations:
        drive = max(0, round(station.mile) - position)
        position += drive

        # Driving `drive` miles turns fuel level f into f - drive.
        arrival_cost = cost[drive:] + [INFINITY] * drive

        # Option 1: drive past. Option 2: stop and fill from level `low` up to `level`.
        # Filling costs (level - low) * price_per_mile, so we only need the best
        # arrival_cost[low] - low * price_per_mile seen so far (a running minimum).
        price_per_mile = station.price / mpg
        leave_cost = arrival_cost[:]
        arrived_with = list(range(tank_range + 1))
        best_low, best_value = None, INFINITY

        for level in range(1, tank_range + 1):
            low = level - 1
            value = arrival_cost[low] - low * price_per_mile
            if value < best_value:
                best_low, best_value = low, value

            fill_cost = best_value + level * price_per_mile + stop_cost
            if fill_cost < leave_cost[level]:
                leave_cost[level] = fill_cost
                arrived_with[level] = best_low

        cost = leave_cost
        history.append((drive, arrived_with))

    last_leg = round(trip_miles) - position
    if last_leg > tank_range or min(cost[last_leg:], default=INFINITY) == INFINITY:
        raise NoRouteFuel(f"There is a gap of more than {tank_range} miles without a fuel station.")

    # Cheapest way to finish, then walk back through the stations to see where we bought fuel.
    level = min(range(last_leg, tank_range + 1), key=lambda f: cost[f])
    stops = []
    for station, (drive, arrived_with) in zip(reversed(stations), reversed(history)):
        arrived = arrived_with[level]
        if arrived < level:
            stops.append(FuelStop(station, gallons=(level - arrived) / mpg))
        level = arrived + drive

    return stops[::-1]
