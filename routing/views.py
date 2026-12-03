import hashlib
import time

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_GET

from .geo import LocationError, resolve_location
from .optimizer import NoFeasiblePlan, plan_fuel_stops
from .routing_api import RoutingError, fetch_route
from .stations import cumulative_miles, stations_along_route


def _float_param(request, name, default, lo, hi):
    raw = request.GET.get(name)
    if raw in (None, ""):
        return default
    try:
        value = float(raw)
    except ValueError:
        raise LocationError(f"{name} must be a number")
    if not lo <= value <= hi:
        raise LocationError(f"{name} must be between {lo} and {hi}")
    return value


def _simplify(coords, miles, every=1.0):
    """Keep about one point per `every` miles so the response stays small."""
    out, nxt = [], 0.0
    for c, m in zip(coords, miles):
        if m >= nxt:
            out.append(c)
            nxt = m + every
    if out[-1] != coords[-1]:
        out.append(coords[-1])
    return out


def plan_trip(start_text, finish_text, start_fuel_miles, stop_cost):
    start = resolve_location(start_text)
    finish = resolve_location(finish_text)
    key = "trip:" + hashlib.sha1(f"{start[:2]}|{finish[:2]}|{start_fuel_miles}|{stop_cost}".encode()).hexdigest()
    cached = cache.get(key)
    if cached:
        return {**cached, "cached": True}

    t0 = time.perf_counter()
    route = fetch_route(start[:2], finish[:2])  # the one external API call
    t_api = time.perf_counter()
    miles = cumulative_miles(route["coords"])
    on_route = stations_along_route(route["coords"], corridor_miles=settings.FUEL_CORRIDOR_MILES)
    # Scale straight-line mile markers to OSRM's road distance so they line up.
    scale = route["miles"] / (miles[-1] or 1.0)
    for s in on_route:
        s.mile *= scale
    stops = plan_fuel_stops(
        on_route, route["miles"], max_range=settings.VEHICLE_RANGE_MILES,
        mpg=settings.VEHICLE_MPG, start_fuel_miles=start_fuel_miles, stop_cost=stop_cost,
    )
    result = {
        "start": {"query": start_text, "label": start[2], "lat": start[0], "lon": start[1]},
        "finish": {"query": finish_text, "label": finish[2], "lat": finish[0], "lon": finish[1]},
        "distance_miles": round(route["miles"], 1),
        "drive_time_hours": round(route["hours"], 1),
        "vehicle": {
            "max_range_miles": settings.VEHICLE_RANGE_MILES,
            "miles_per_gallon": settings.VEHICLE_MPG,
            "start_fuel_miles": settings.VEHICLE_RANGE_MILES if start_fuel_miles is None else start_fuel_miles,
        },
        "stop_cost_used_for_planning": stop_cost,
        "fuel_stops": [
            {
                "stop": n,
                "mile_marker": round(st.station.mile, 1),
                "name": st.station.info["name"],
                "address": st.station.info["address"],
                "city": st.station.info["city"],
                "state": st.station.info["state"],
                "lat": st.station.info["lat"],
                "lon": st.station.info["lon"],
                "price_per_gallon": round(st.station.price, 3),
                "gallons": round(st.gallons, 2),
                "cost": round(st.cost, 2),
            }
            for n, st in enumerate(stops, 1)
        ],
        "total_gallons_purchased": round(sum(s.gallons for s in stops), 2),
        "total_fuel_cost": round(sum(s.cost for s in stops), 2),
        "stations_considered": len(on_route),
        "route": {"type": "LineString", "coordinates": _simplify(route["coords"], miles)},
        "timing_ms": {
            "routing_api": round((t_api - t0) * 1000),
            "optimisation": round((time.perf_counter() - t_api) * 1000),
        },
        "external_api_calls": 1,
    }
    cache.set(key, result, settings.TRIP_CACHE_SECONDS)
    return {**result, "cached": False}


def _trip_from_request(request):
    start_fuel = _float_param(request, "start_fuel_miles", None, 0, settings.VEHICLE_RANGE_MILES)
    stop_cost = _float_param(request, "stop_cost", settings.STOP_COST_USD, 0, 500)
    return plan_trip(request.GET.get("start", ""), request.GET.get("finish", ""), start_fuel, stop_cost)


def _error(status, message):
    return JsonResponse({"error": message}, status=status)


@require_GET
def route_view(request):
    try:
        trip = _trip_from_request(request)
    except LocationError as e:
        return _error(400, str(e))
    except NoFeasiblePlan as e:
        return _error(422, str(e))
    except RoutingError as e:
        return _error(502, str(e))
    query = urlencode({k: v for k, v in request.GET.items()})
    trip["map_url"] = request.build_absolute_uri(f"{reverse('route-map')}?{query}")
    return JsonResponse(trip)


@require_GET
def map_view(request):
    try:
        trip = _trip_from_request(request)
    except (LocationError, NoFeasiblePlan, RoutingError) as e:
        return render(request, "routing/map.html", {"error": str(e)}, status=400)
    return render(request, "routing/map.html", {"trip": trip})
