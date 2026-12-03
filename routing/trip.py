import time

from django.conf import settings
from django.core.cache import cache

from .fuel_planner import plan_fuel_stops
from .osrm import get_route
from .stations import miles_along, stations_near_route


def simplify(points, miles, every=1):
    """Keep about one point per mile so the response stays small."""
    kept, next_mile = [], 0
    for point, mile in zip(points, miles):
        if mile >= next_mile:
            kept.append(point)
            next_mile = mile + every
    if kept[-1] != points[-1]:
        kept.append(points[-1])
    return kept


def plan_trip(start, finish, start_fuel=None, stop_cost=None):
    """start/finish are (lat, lon, label). Returns the trip as a dict ready for JSON."""
    if stop_cost is None:
        stop_cost = settings.STOP_COST

    cache_key = f"trip:{start[:2]}:{finish[:2]}:{start_fuel}:{stop_cost}"
    trip = cache.get(cache_key)
    if trip:
        return {**trip, "cached": True}

    started = time.perf_counter()
    route = get_route(start[:2], finish[:2])  # the only call to an outside API
    route_seconds = time.perf_counter() - started

    stations = stations_near_route(route["points"], max_distance=settings.MAX_DISTANCE_FROM_ROUTE)
    # Mile markers come from straight lines between route points; scale them to the road distance.
    miles = miles_along(route["points"])
    scale = route["miles"] / miles[-1] if miles[-1] else 1
    for station in stations:
        station.mile *= scale

    stops = plan_fuel_stops(
        stations,
        trip_miles=route["miles"],
        tank_range=settings.TANK_RANGE_MILES,
        mpg=settings.MILES_PER_GALLON,
        start_fuel=start_fuel,
        stop_cost=stop_cost,
    )

    trip = {
        "start": {"name": start[2], "lat": start[0], "lon": start[1]},
        "finish": {"name": finish[2], "lat": finish[0], "lon": finish[1]},
        "distance_miles": round(route["miles"], 1),
        "drive_hours": round(route["hours"], 1),
        "total_fuel_cost": round(sum(stop.cost for stop in stops), 2),
        "total_gallons": round(sum(stop.gallons for stop in stops), 2),
        "fuel_stops": [
            {
                "stop": number,
                "mile": round(stop.station.mile, 1),
                "name": stop.station.data.name,
                "address": stop.station.data.address,
                "city": stop.station.data.city,
                "state": stop.station.data.state,
                "lat": stop.station.data.lat,
                "lon": stop.station.data.lon,
                "price_per_gallon": round(stop.station.price, 3),
                "gallons": round(stop.gallons, 2),
                "cost": round(stop.cost, 2),
            }
            for number, stop in enumerate(stops, start=1)
        ],
        "assumptions": {
            "tank_range_miles": settings.TANK_RANGE_MILES,
            "miles_per_gallon": settings.MILES_PER_GALLON,
            "start_fuel_miles": settings.TANK_RANGE_MILES if start_fuel is None else start_fuel,
            "stop_cost": stop_cost,
        },
        "route": {"type": "LineString", "coordinates": simplify(route["points"], miles)},
        "stations_checked": len(stations),
        "routing_api_calls": 1,
        "timing_ms": {
            "routing_api": round(route_seconds * 1000),
            "total": round((time.perf_counter() - started) * 1000),
        },
    }
    cache.set(cache_key, trip, settings.TRIP_CACHE_SECONDS)
    return {**trip, "cached": False}
