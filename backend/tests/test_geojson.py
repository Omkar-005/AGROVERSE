"""GeoJSON field and phone normalisation. Needs GEOS but no database."""

import pytest
from rest_framework import serializers

from core.otp import OTPError, normalize_phone
from core.serializers import GeoJSONField

POINT = GeoJSONField("Point")
POLY = GeoJSONField("Polygon")
SQUARE = [[73.0, 19.0], [73.1, 19.0], [73.1, 19.1], [73.0, 19.1], [73.0, 19.0]]


def test_point_roundtrip_keeps_lng_lat_order():
    p = POINT.to_internal_value({"type": "Point", "coordinates": [73.7898, 19.9975]})
    assert p.srid == 4326
    assert (p.x, p.y) == (73.7898, 19.9975)
    assert POINT.to_representation(p) == {"type": "Point", "coordinates": [73.7898, 19.9975]}


@pytest.mark.parametrize(
    "bad",
    [
        {"type": "Point", "coordinates": [181, 0]},
        {"type": "Point", "coordinates": [0, 91]},
        {"type": "Point", "coordinates": [1]},
        {"type": "Point", "coordinates": ["a", "b"]},
        {"type": "Point"},
        {"type": "Polygon", "coordinates": [SQUARE]},
        "POINT(1 2)",
        None,
        [],
    ],
)
def test_bad_points_rejected(bad):
    with pytest.raises(serializers.ValidationError):
        POINT.to_internal_value(bad)


def test_polygon_roundtrip():
    poly = POLY.to_internal_value({"type": "Polygon", "coordinates": [SQUARE]})
    assert poly.srid == 4326
    assert POLY.to_representation(poly)["coordinates"] == [SQUARE]


@pytest.mark.parametrize(
    "rings",
    [
        [],
        [[[0, 0], [1, 0], [1, 1]]],  # unclosed ring, too few points
        [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]],  # bow-tie: self-intersecting
        [[[0, 0], [1, 0], [1, 1], [0, 1]]],  # unclosed
    ],
)
def test_bad_polygons_rejected(rings):
    with pytest.raises(serializers.ValidationError):
        POLY.to_internal_value({"type": "Polygon", "coordinates": rings})


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("9876543210", "+919876543210"),
        ("+91 98765-43210", "+919876543210"),
        ("919876543210", "+919876543210"),
    ],
)
def test_phone_normalisation(raw, expected):
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize("bad", ["", "12345", "5876543210", "98765432101", "abcdefghij"])
def test_bad_phones(bad):
    with pytest.raises(OTPError):
        normalize_phone(bad)
