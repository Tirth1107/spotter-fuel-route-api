from django.urls import path

from routing import views

urlpatterns = [
    path("api/route/", views.route_view, name="route"),
    path("api/route/map/", views.map_view, name="route-map"),
]
