import pytest
from rest_framework.test import APIClient

from core.otp import LocMemOTPBackend

from .factories import FarmerProfileFactory, FPOFactory, UserFactory


@pytest.fixture(autouse=True)
def _clear_otp_outbox():
    LocMemOTPBackend.outbox.clear()


@pytest.fixture
def client():
    return APIClient()


def client_for(user):
    c = APIClient()
    c.force_authenticate(user=user)
    return c


@pytest.fixture
def farmer_a(db):
    return FarmerProfileFactory()


@pytest.fixture
def farmer_b(db):
    return FarmerProfileFactory()


@pytest.fixture
def fpo(db):
    return FPOFactory()


@pytest.fixture
def admin_user(db):
    return UserFactory(role_code="platform_admin")


def last_otp(phone):
    for p, code in reversed(LocMemOTPBackend.outbox):
        if p == phone:
            return code
    raise AssertionError(f"no OTP sent to {phone}")


def point_json(lng=73.79, lat=19.99):
    return {"type": "Point", "coordinates": [lng, lat]}
