import requests
from django.conf import settings

METERS_PER_MILE = 1609.344


class RoutingError(Exception):
    pass


def get_route(start, finish):
    """One request to OSRM for the driving route between two (lat, lon) points."""
    coords = f"{start[1]},{start[0]};{finish[1]},{finish[0]}"  # OSRM wants lon,lat
    try:
        response = requests.get(
            f"{settings.OSRM_URL}/route/v1/driving/{coords}",
            params={"overview": "full", "geometries": "geojson"},
            timeout=20,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as e:
        raise RoutingError(f"Routing service is not available: {e}") from e

    if data.get("code") != "Ok":
        raise RoutingError(f"No route found ({data.get('code', response.status_code)}).")

    route = data["routes"][0]
    return {
        "points": route["geometry"]["coordinates"],  # [[lon, lat], ...]
        "miles": route["distance"] / METERS_PER_MILE,
        "hours": route["duration"] / 3600,
    }
