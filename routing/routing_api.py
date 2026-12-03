"""The only external call: one OSRM request for the driving route (free, no key)."""
import requests
from django.conf import settings

METERS_PER_MILE = 1609.344


class RoutingError(RuntimeError):
    pass


def fetch_route(start, finish):
    """start/finish: (lat, lon). Returns dict(coords=[(lon, lat)...], miles, hours)."""
    url = (
        f"{settings.OSRM_URL}/route/v1/driving/"
        f"{start[1]:.6f},{start[0]:.6f};{finish[1]:.6f},{finish[0]:.6f}"
    )
    try:
        r = requests.get(url, params={"overview": "full", "geometries": "geojson"}, timeout=20)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise RoutingError(f"routing service unavailable: {e}") from e
    if r.status_code != 200 or data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError(f"no route found ({data.get('code') or r.status_code})")
    route = data["routes"][0]
    return {
        "coords": [tuple(c) for c in route["geometry"]["coordinates"]],
        "miles": route["distance"] / METERS_PER_MILE,
        "hours": route["duration"] / 3600,
    }
