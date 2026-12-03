from django.conf import settings
from rest_framework import serializers

from .locations import LocationError, parse_location


class LocationField(serializers.CharField):
    def to_internal_value(self, data):
        try:
            return parse_location(super().to_internal_value(data))
        except LocationError as e:
            raise serializers.ValidationError(str(e)) from e


class TripQuerySerializer(serializers.Serializer):
    start = LocationField(help_text='"City, ST" or "lat,lon"')
    finish = LocationField(help_text='"City, ST" or "lat,lon"')
    start_fuel_miles = serializers.FloatField(
        required=False, min_value=0, max_value=settings.TANK_RANGE_MILES
    )
    stop_cost = serializers.FloatField(required=False, min_value=0, max_value=500)
