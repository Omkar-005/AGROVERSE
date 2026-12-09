"""Geo helpers. Distances for ranking use the great-circle formula; database-side radius
filtering uses PostGIS geography (metres) and is what listings searches should call."""

from math import asin, cos, radians, sin, sqrt

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lng1: float, lat1: float, lng2: float, lat2: float) -> float:
    p1, p2 = radians(lat1), radians(lat2)
    dlat, dlng = p2 - p1, radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(p1) * cos(p2) * sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


def point(lng: float, lat: float) -> Point:
    return Point(lng, lat, srid=4326)


def within_km(queryset, field: str, origin: Point, km: float):
    """Rows whose geography `field` lies within `km` of origin, with `distance_m` annotated."""
    return (
        queryset.filter(**{f"{field}__dwithin": (origin, D(km=km))})
        .annotate(distance_m=Distance(field, origin))
        .order_by("distance_m")
    )
