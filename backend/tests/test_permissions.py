"""Layer 1: the role on the route."""

import pytest

from .conftest import client_for, point_json
from .factories import FarmerProfileFactory, MembershipFactory, UserFactory

pytestmark = pytest.mark.django_db


def test_unauthenticated_is_401_everywhere(client):
    for url in ["/api/v1/farms/", "/api/v1/farmers/", "/api/v1/fpos/", "/api/v1/memberships/",
                "/api/v1/documents/", "/api/v1/notifications/"]:  # fmt: skip
        assert client.get(url).status_code == 401, url


@pytest.mark.parametrize(
    "role",
    ["agri_buyer", "industrial_buyer", "machinery_provider", "labour_provider", "scheme_admin"],
)
def test_non_farm_roles_are_refused_on_farm_and_farmer_routes(role):
    c = client_for(UserFactory(role_code=role))
    assert c.get("/api/v1/farms/").status_code == 403
    assert c.get("/api/v1/farmers/").status_code == 403
    assert (
        c.post("/api/v1/farms/", {"name": "x", "location": point_json()}, format="json").status_code
        == 403
    )


def test_only_fpo_role_can_register_an_fpo():
    farmer = client_for(FarmerProfileFactory().user)
    body = {"name": "Nashik FPO", "registration_number": "R-1"}
    assert farmer.post("/api/v1/fpos/", body, format="json").status_code == 403
    fpo_user = UserFactory(role_code="fpo")
    r = client_for(fpo_user).post("/api/v1/fpos/", body, format="json")
    assert r.status_code == 201, r.content
    assert r.data["admin_id"] == str(fpo_user.id)


def test_fpo_cannot_register_two_fpos():
    c = client_for(UserFactory(role_code="fpo"))
    assert (
        c.post(
            "/api/v1/fpos/", {"name": "A", "registration_number": "R-1"}, format="json"
        ).status_code
        == 201
    )
    r = c.post("/api/v1/fpos/", {"name": "B", "registration_number": "R-2"}, format="json")
    assert r.status_code == 400


def test_only_farmer_can_grant_or_revoke_consent():
    m = MembershipFactory()
    fpo_client = client_for(m.fpo.admin)
    assert (
        fpo_client.post(f"/api/v1/memberships/{m.id}/grant-consent/", {}, format="json").status_code
        == 403
    )
    assert fpo_client.post(f"/api/v1/memberships/{m.id}/revoke-consent/").status_code == 403
    buyer = client_for(UserFactory(role_code="agri_buyer"))
    assert buyer.get("/api/v1/memberships/").status_code == 403


def test_only_fpo_can_invite_farmers():
    farmer = FarmerProfileFactory()
    r = client_for(farmer.user).post(
        "/api/v1/memberships/", {"farmer_username": farmer.user.username}, format="json"
    )
    assert r.status_code == 403


def test_status_field_writes_are_rejected():
    m = MembershipFactory()
    r = client_for(m.fpo.admin).post(
        "/api/v1/memberships/",
        {"farmer_username": m.farmer.user.username, "status": "active"},
        format="json",
    )
    assert r.status_code == 400
    assert "status" in r.data


def test_openapi_schema_is_served(client):
    r = client.get("/api/v1/schema/")
    assert r.status_code == 200
    assert b"/api/v1/auth/me/" in r.content
