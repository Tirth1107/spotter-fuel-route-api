from collections import defaultdict
from functools import lru_cache

from .fuel_planner import Station
from .locations import distance_miles
from .models import FuelStation

GRID_SIZE = 0.25  # degrees, about 17 miles


def grid_cell(lat, lon):
    return int(lat // GRID_SIZE), int(lon // GRID_SIZE)


@lru_cache
def stations_by_cell():
    """All stations grouped by grid cell, loaded once so a request never queries them again."""
    grid = defaultdict(list)
    for station in FuelStation.objects.exclude(lat=None):
        grid[grid_cell(station.lat, station.lon)].append(station)
    return grid


def miles_along(points):
    """Distance from the start of the route to each [lon, lat] point."""
    miles = [0.0]
    for (lon1, lat1), (lon2, lat2) in zip(points, points[1:]):
        miles.append(miles[-1] + distance_miles(lat1, lon1, lat2, lon2))
    return miles


def stations_near_route(points, max_distance=10, sample_every=2):
    """Stations within `max_distance` miles of the route, with their mile marker on it."""
    grid = stations_by_cell()
    miles = miles_along(points)
    found = {}  # station id -> (distance from route, mile marker, station)
    next_sample = 0

    for (lon, lat), mile in zip(points, miles):
        if mile < next_sample:
            continue
        next_sample = mile + sample_every

        row, col = grid_cell(lat, lon)
        for r in range(row - 1, row + 2):
            for c in range(col - 1, col + 2):
                for station in grid.get((r, c), []):
                    distance = distance_miles(lat, lon, station.lat, station.lon)
                    if distance <= max_distance and (
                        station.id not in found or distance < found[station.id][0]
                    ):
                        found[station.id] = (distance, mile, station)

    return [
        Station(mile=mile, price=float(station.price), data=station) for _, mile, station in found.values()
    ]
