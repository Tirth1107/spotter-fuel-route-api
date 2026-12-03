from django.urls import path

from routing.views import RouteView, route_map

urlpatterns = [
    path("api/route/", RouteView.as_view(), name="route"),
    path("api/route/map/", route_map, name="route-map"),
]
