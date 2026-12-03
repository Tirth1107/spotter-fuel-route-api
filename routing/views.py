from django.shortcuts import render
from django.urls import reverse
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .fuel_planner import NoRouteFuel
from .osrm import RoutingError
from .serializers import TripQuerySerializer
from .trip import plan_trip


def trip_from_query(params):
    query = TripQuerySerializer(data=params)
    query.is_valid(raise_exception=True)
    data = query.validated_data
    return plan_trip(
        data["start"],
        data["finish"],
        start_fuel=data.get("start_fuel_miles"),
        stop_cost=data.get("stop_cost"),
    )


class RouteView(APIView):
    """GET /api/route/?start=New York, NY&finish=Los Angeles, CA"""

    def get(self, request):
        try:
            trip = trip_from_query(request.query_params)
        except NoRouteFuel as e:
            return Response({"error": str(e)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        except RoutingError as e:
            return Response({"error": str(e)}, status=status.HTTP_502_BAD_GATEWAY)

        map_path = f"{reverse('route-map')}?{request.META.get('QUERY_STRING', '')}"
        trip["map_url"] = request.build_absolute_uri(map_path)
        return Response(trip)


def route_map(request):
    """The same trip drawn on a map, for opening in a browser."""
    try:
        trip = trip_from_query(request.GET)
    except ValidationError as e:
        return render(request, "routing/map.html", {"error": e.detail}, status=400)
    except (NoRouteFuel, RoutingError) as e:
        return render(request, "routing/map.html", {"error": str(e)}, status=400)
    return render(request, "routing/map.html", {"trip": trip})
