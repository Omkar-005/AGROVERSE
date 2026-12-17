"""Registration: name, role, username and PIN. No phone number, no SMS, no code."""

import pytest

from core.models import FarmerProfile, User

pytestmark = pytest.mark.django_db

REGISTER = "/api/v1/auth/register/"


def register(client, role="farmer", name="Asha", username="asha_k", pin="482915", **extra):
    return client.post(
        REGISTER,
        {"name": name, "role": role, "username": username, "pin": pin, **extra},
        format="json",
    )


def test_register_creates_farmer_profile_and_returns_role(client):
    r = register(client)
    assert r.status_code == 201, r.content
    assert {"access", "refresh"} <= r.data.keys()
    user = User.objects.get(username="asha_k")
    assert user.role_code == "farmer"
    assert user.phone is None  # nothing asks for a phone number
    assert FarmerProfile.objects.filter(user=user).exists()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    me = client.get("/api/v1/auth/me/")
    assert me.status_code == 200
    assert me.data["role"] == "farmer"
    assert me.data["username"] == "asha_k"
    assert "phone" not in me.data
    assert me.data["is_demo_data"] is False and me.data["must_change_pin"] is False


def test_there_is_no_otp_or_phone_login_endpoint_any_more(client):
    for path in ("/api/v1/auth/otp/request/", "/api/v1/auth/login/"):
        assert client.post(path, {"phone": "9876543210"}, format="json").status_code == 404


def test_a_phone_number_sent_to_register_is_ignored(client):
    assert register(client, phone="9876543210").status_code == 201
    assert User.objects.get(username="asha_k").phone is None


def test_two_people_can_register_without_a_phone_number(client):
    # phone is UNIQUE but NULL: many accounts may have none
    assert register(client).status_code == 201
    assert register(client, username="bala_p", name="Bala").status_code == 201
    assert User.objects.filter(phone__isnull=True).count() == 2


@pytest.mark.parametrize("role", ["platform_admin", "scheme_admin", "industrial_buyer", "nonsense"])
def test_cannot_self_register_privileged_roles(client, role):
    r = register(client, role=role)
    assert r.status_code == 400
    assert not User.objects.exists()


def test_register_non_farmer_gets_no_farmer_profile(client):
    r = register(client, role="agri_buyer")
    assert r.status_code == 201
    assert not FarmerProfile.objects.exists()


def test_register_needs_a_pin_and_a_username(client):
    for missing in ("pin", "username", "name"):
        body = {"name": "A", "role": "farmer", "username": "asha_k", "pin": "482915"}
        del body[missing]
        assert client.post(REGISTER, body, format="json").status_code == 400
    assert not User.objects.exists()


def test_login_then_refresh(client):
    r = register(client)
    refreshed = client.post("/api/v1/auth/token/refresh/", {"refresh": r.data["refresh"]})
    assert refreshed.status_code == 200
    assert "access" in refreshed.data
