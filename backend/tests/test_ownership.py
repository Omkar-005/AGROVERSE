"""Layer 2: object ownership, enforced in get_queryset, so other people's rows are 404."""

import pytest

from core.models import Farm

from .conftest import client_for, point_json
from .factories import FarmFactory

pytestmark = pytest.mark.django_db


def test_farmer_creates_farm_with_point_and_reads_it_back(farmer_a):
    c = client_for(farmer_a.user)
    body = {
        "name": "North plot",
        "location": point_json(73.7898, 19.9975),
        "area": "2.500",
        "area_unit": "acre",
        "irrigation_source": "drip",
    }
    created = c.post("/api/v1/farms/", body, format="json")
    assert created.status_code == 201, created.content
    farm_id = created.data["id"]
    # A fresh client = what a page refresh does.
    again = client_for(farmer_a.user).get(f"/api/v1/farms/{farm_id}/")
    assert again.status_code == 200
    assert again.data["location"]["coordinates"] == [73.7898, 19.9975]
    assert again.data["name"] == "North plot"
    assert again.data["area"] == "2.500"
    assert again.data["is_demo_data"] is False
    assert Farm.objects.get(pk=farm_id).owner_id == farmer_a.id


def test_second_farmer_cannot_read_or_modify_first_farmers_farm(farmer_a, farmer_b):
    farm = FarmFactory(owner=farmer_a)
    b = client_for(farmer_b.user)
    url = f"/api/v1/farms/{farm.id}/"
    assert b.get(url).status_code == 404
    assert b.patch(url, {"name": "hijack"}, format="json").status_code == 404
    assert b.put(url, {"name": "x", "location": point_json()}, format="json").status_code == 404
    assert b.delete(url).status_code == 404
    assert b.get("/api/v1/farms/").data["results"] == []
    farm.refresh_from_db()
    assert farm.name != "hijack"
    assert Farm.objects.filter(pk=farm.pk).exists()


def test_farmer_cannot_create_farm_for_another_farmer(farmer_a, farmer_b):
    r = client_for(farmer_b.user).post(
        "/api/v1/farms/",
        {"name": "x", "location": point_json(), "farmer": str(farmer_a.id)},
        format="json",
    )
    assert r.status_code == 403
    assert not Farm.objects.exists()


def test_ownership_cannot_be_transferred_by_update(farmer_a, farmer_b):
    farm = FarmFactory(owner=farmer_a)
    r = client_for(farmer_a.user).patch(
        f"/api/v1/farms/{farm.id}/", {"farmer": str(farmer_b.id)}, format="json"
    )
    assert r.status_code == 200
    farm.refresh_from_db()
    assert farm.owner_id == farmer_a.id


def test_farmer_profile_visibility_and_update(farmer_a, farmer_b):
    a = client_for(farmer_a.user)
    assert [f["id"] for f in a.get("/api/v1/farmers/").data["results"]] == [str(farmer_a.id)]
    assert a.get(f"/api/v1/farmers/{farmer_b.id}/").status_code == 404
    assert (
        client_for(farmer_b.user)
        .patch(f"/api/v1/farmers/{farmer_a.id}/", {"village": "x"}, format="json")
        .status_code
        == 404
    )
    r = a.patch(
        "/api/v1/farmers/me/",
        {
            "village": "Sinnar",
            "district": "Nashik",
            "land_area": "5.000",
            "land_area_unit": "hectare",
            "name": "Asha Pawar",
        },
        format="json",
    )  # fmt: skip
    assert r.status_code == 200, r.content
    again = client_for(farmer_a.user).get("/api/v1/farmers/me/")
    assert again.data["village"] == "Sinnar"
    assert again.data["name"] == "Asha Pawar"
    assert again.data["land_area_unit"] == "hectare"


def test_platform_admin_can_see_all_farms(admin_user, farmer_a, farmer_b):
    FarmFactory(owner=farmer_a)
    FarmFactory(owner=farmer_b)
    r = client_for(admin_user).get("/api/v1/farms/")
    assert len(r.data["results"]) == 2


@pytest.mark.parametrize(
    "location",
    [
        {"type": "Point", "coordinates": [200, 19]},
        {"type": "Point", "coordinates": [73.7, 95]},
        {"type": "Point", "coordinates": [73.7]},
        {"type": "Polygon", "coordinates": []},
        "not geojson",
        None,
    ],
)
def test_invalid_locations_rejected(farmer_a, location):
    r = client_for(farmer_a.user).post(
        "/api/v1/farms/", {"name": "x", "location": location}, format="json"
    )
    assert r.status_code == 400


def test_boundary_must_contain_the_point(farmer_a):
    ring = [[73.0, 19.0], [73.1, 19.0], [73.1, 19.1], [73.0, 19.1], [73.0, 19.0]]
    c = client_for(farmer_a.user)
    outside = c.post(
        "/api/v1/farms/",
        {"name": "x", "location": point_json(74.0, 20.0),
         "boundary": {"type": "Polygon", "coordinates": [ring]}},
        format="json",
    )  # fmt: skip
    assert outside.status_code == 400
    ok = c.post(
        "/api/v1/farms/",
        {"name": "x", "location": point_json(73.05, 19.05),
         "boundary": {"type": "Polygon", "coordinates": [ring]}},
        format="json",
    )  # fmt: skip
    assert ok.status_code == 201, ok.content
    assert ok.data["boundary"]["type"] == "Polygon"


def test_unclosed_or_self_intersecting_polygon_rejected(farmer_a):
    bowtie = [[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]
    r = client_for(farmer_a.user).post(
        "/api/v1/farms/",
        {"name": "x", "location": point_json(0.5, 0.5),
         "boundary": {"type": "Polygon", "coordinates": [bowtie]}},
        format="json",
    )  # fmt: skip
    assert r.status_code == 400


def test_area_and_unit_must_come_together_and_be_positive(farmer_a):
    c = client_for(farmer_a.user)
    base = {"name": "x", "location": point_json()}
    assert c.post("/api/v1/farms/", {**base, "area": "1.000"}, format="json").status_code == 400
    assert (
        c.post(
            "/api/v1/farms/", {**base, "area": "-1", "area_unit": "acre"}, format="json"
        ).status_code
        == 400
    )
    assert (
        c.post(
            "/api/v1/farms/", {**base, "area": "1.000", "area_unit": "acre"}, format="json"
        ).status_code
        == 201
    )


def test_database_check_constraints_back_the_serializer(farmer_a):
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        FarmFactory(owner=farmer_a, area=None)  # unit set but no area
