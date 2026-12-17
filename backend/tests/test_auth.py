import pytest
from django.conf import settings

from core.models import FarmerProfile, OTPChallenge, User
from core.otp import LocMemOTPBackend

from .conftest import last_otp

pytestmark = pytest.mark.django_db

PHONE = "9876543210"
NORMALISED = "+919876543210"


def register(client, phone=PHONE, role="farmer", name="Asha", username="asha_k", pin="482915"):
    client.post("/api/v1/auth/otp/request/", {"phone": phone}, format="json")
    return client.post(
        "/api/v1/auth/register/",
        {
            "phone": phone,
            "otp": last_otp(NORMALISED),
            "name": name,
            "role": role,
            "username": username,
            "pin": pin,
        },
        format="json",
    )


def test_otp_request_sends_code_and_normalises_phone(client):
    r = client.post("/api/v1/auth/otp/request/", {"phone": "+91 98765-43210"}, format="json")
    assert r.status_code == 202
    assert LocMemOTPBackend.outbox[-1][0] == NORMALISED
    assert len(last_otp(NORMALISED)) == 6


@pytest.mark.parametrize("bad", ["12345", "5876543210", "abcdefghij", ""])
def test_invalid_phone_rejected(client, bad):
    assert (
        client.post("/api/v1/auth/otp/request/", {"phone": bad}, format="json").status_code == 400
    )


def test_register_creates_farmer_profile_and_returns_role(client):
    r = register(client)
    assert r.status_code == 201, r.content
    assert {"access", "refresh"} <= r.data.keys()
    user = User.objects.get(phone=NORMALISED)
    assert user.role_code == "farmer"
    assert FarmerProfile.objects.filter(user=user).exists()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    me = client.get("/api/v1/auth/me/")
    assert me.status_code == 200
    assert me.data["role"] == "farmer"
    assert me.data["phone"] == NORMALISED
    assert me.data["is_demo_data"] is False


def test_register_duplicate_phone_is_409(client):
    assert register(client).status_code == 201
    assert register(client).status_code == 409


@pytest.mark.parametrize("role", ["platform_admin", "scheme_admin", "industrial_buyer", "nonsense"])
def test_cannot_self_register_privileged_roles(client, role):
    r = register(client, role=role)
    assert r.status_code == 400
    assert not User.objects.filter(phone=NORMALISED).exists()


def test_register_non_farmer_gets_no_farmer_profile(client):
    r = register(client, role="agri_buyer")
    assert r.status_code == 201
    assert not FarmerProfile.objects.exists()


def test_wrong_otp_rejected(client):
    client.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    r = client.post(
        "/api/v1/auth/register/",
        {
            "phone": PHONE,
            "otp": "000000",
            "name": "x",
            "role": "farmer",
            "username": "asha_k",
            "pin": "482915",
        },
        format="json",
    )
    assert r.status_code == 400
    assert not User.objects.exists()


def test_otp_is_single_use(client):
    register(client)
    code = last_otp(NORMALISED)
    r = client.post("/api/v1/auth/login/", {"phone": PHONE, "otp": code}, format="json")
    assert r.status_code == 400


def test_wrong_attempts_are_counted_and_lock_the_code(client):
    """Regression: the attempt counter must survive the failed request's transaction."""
    client.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    good = last_otp(NORMALISED)
    wrong = "000000" if good != "000000" else "111111"
    for _ in range(settings.OTP_MAX_ATTEMPTS):
        client.post("/api/v1/auth/login/", {"phone": PHONE, "otp": wrong}, format="json")
    assert OTPChallenge.objects.get(phone=NORMALISED).attempts == settings.OTP_MAX_ATTEMPTS
    r = client.post("/api/v1/auth/login/", {"phone": PHONE, "otp": good}, format="json")
    assert r.status_code == 400


def test_login_then_refresh(client):
    register(client)
    client.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    r = client.post(
        "/api/v1/auth/login/", {"phone": PHONE, "otp": last_otp(NORMALISED)}, format="json"
    )
    assert r.status_code == 200
    assert r.data["user"]["role"] == "farmer"
    refreshed = client.post("/api/v1/auth/token/refresh/", {"refresh": r.data["refresh"]})
    assert refreshed.status_code == 200
    assert "access" in refreshed.data


def test_login_unknown_phone_is_404(client):
    client.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    r = client.post(
        "/api/v1/auth/login/", {"phone": PHONE, "otp": last_otp(NORMALISED)}, format="json"
    )
    assert r.status_code == 404


def test_me_requires_authentication(client):
    assert client.get("/api/v1/auth/me/").status_code == 401


def test_otp_hourly_limit(client):
    for _ in range(settings.OTP_MAX_PER_HOUR):
        assert (
            client.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json").status_code
            == 202
        )
    r = client.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    assert r.status_code == 429


def test_roles_endpoint_lists_only_self_service_roles(client):
    r = client.get("/api/v1/roles/")
    codes = {x["code"] for x in r.data}
    assert len(codes) > 0
    assert codes == {
        "farmer", "fpo", "agri_buyer", "machinery_provider", "labour_provider",
    }  # fmt: skip
    assert "industrial_buyer" not in codes


# ---- registration purpose: a registered phone is refused before any code is issued ----------


def test_register_purpose_refuses_registered_phone_before_any_send(client):
    assert register(client).status_code == 201  # PHONE now has an account
    LocMemOTPBackend.outbox.clear()
    before = OTPChallenge.objects.count()
    assert before > 0  # presence: the first registration really created a challenge
    r = client.post(
        "/api/v1/auth/otp/request/", {"phone": PHONE, "purpose": "register"}, format="json"
    )
    assert r.status_code == 409
    assert r.data["code"] == "phone_registered"
    assert LocMemOTPBackend.outbox == []  # the SMS backend was never called
    assert OTPChallenge.objects.count() == before  # nothing issued, nothing counted


def test_register_purpose_for_a_new_phone_sends_one_code(client):
    r = client.post(
        "/api/v1/auth/otp/request/", {"phone": PHONE, "purpose": "register"}, format="json"
    )
    assert r.status_code == 202
    assert len(LocMemOTPBackend.outbox) == 1
    assert LocMemOTPBackend.outbox[0][0] == NORMALISED


def test_refused_register_requests_do_not_use_up_the_hourly_limit(client, settings):
    assert register(client).status_code == 201
    for _ in range(settings.OTP_MAX_PER_HOUR + 2):
        r = client.post(
            "/api/v1/auth/otp/request/", {"phone": PHONE, "purpose": "register"}, format="json"
        )
        assert r.status_code == 409
    # The real owner can still ask for a login code afterwards.
    LocMemOTPBackend.outbox.clear()
    r = client.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    assert r.status_code == 202
    assert len(LocMemOTPBackend.outbox) == 1


def test_default_purpose_is_login_and_unchanged_for_a_registered_phone(client):
    assert register(client).status_code == 201
    LocMemOTPBackend.outbox.clear()
    r = client.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    assert r.status_code == 202
    assert len(LocMemOTPBackend.outbox) == 1


def test_unknown_purpose_is_rejected(client):
    r = client.post("/api/v1/auth/otp/request/", {"phone": PHONE, "purpose": "x"}, format="json")
    assert r.status_code == 400
    assert LocMemOTPBackend.outbox == []
