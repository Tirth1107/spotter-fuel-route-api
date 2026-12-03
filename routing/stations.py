"""Find fuel stations along a route using an in-memory grid (built once per process)."""
import math
from collections import defaultdict
from functools import lru_cache

from .geo import haversine_miles
from .models import FuelStation
from .optimizer import Station

CELL_DEG = 0.25  # ~17 miles of latitude per grid cell


def _cell(lat, lon):
    return int(math.floor(lat / CELL_DEG)), int(math.floor(lon / CELL_DEG))


@lru_cache(maxsize=1)
def station_index():
    grid = defaultdict(list)
    for s in FuelStation.objects.exclude(lat=None).values(
        "id", "name", "address", "city", "state", "price", "lat", "lon"
    ):
        s["price"] = float(s["price"])
        grid[_cell(s["lat"], s["lon"])].append(s)
    return grid


def cumulative_miles(coords):
    """coords: [(lon, lat), ...] as GeoJSON gives them. Returns miles from the start for each point."""
    out, total = [0.0], 0.0
    for (lon1, lat1), (lon2, lat2) in zip(coords, coords[1:]):
        total += haversine_miles(lat1, lon1, lat2, lon2)
        out.append(total)
    return out


def stations_along_route(coords, corridor_miles=10.0, step_miles=2.0):
    """Stations within corridor_miles of the route, each with its mile marker along the route."""
    grid = station_index()
    miles = cumulative_miles(coords)
    reach = math.ceil(corridor_miles / (CELL_DEG * 49)) + 1  # cells to scan around a point (lon cells shrink with latitude)
    best = {}  # station id -> (distance off route, mile marker, station)
    next_sample = 0.0
    for (lon, lat), mile in zip(coords, miles):
        if mile < next_sample and mile != miles[-1]:
            continue
        next_sample = mile + step_miles
        ci, cj = _cell(lat, lon)
        for di in range(-reach, reach + 1):
            for dj in range(-reach, reach + 1):
                for s in grid.get((ci + di, cj + dj), ()):
                    d = haversine_miles(lat, lon, s["lat"], s["lon"])
                    if d <= corridor_miles and (s["id"] not in best or d < best[s["id"]][0]):
                        best[s["id"]] = (d, mile, s)
    return [
        Station(mile=mile, price=s["price"], info={**s, "miles_off_route": round(d, 1)})
        for d, mile, s in best.values()
    ]
