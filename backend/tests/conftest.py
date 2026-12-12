import os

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


def skip_unless(condition: bool, reason: str) -> None:
    """Skip when the machine lacks something (no PostGIS, no btree_gist).

    In CI the database is a real PostGIS image, so a missing capability must FAIL, never skip:
    REQUIRE_NO_SKIPS=1 makes the guards fall through, and the test then fails on its own assertion.
    """
    if condition or os.environ.get("REQUIRE_NO_SKIPS"):
        return
    pytest.skip(reason)


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """CI mutation check only. CI_MUTATION_DROP_EXCLUDE=1 drops the double-booking EXCLUDE
    constraint from the test database, so the gate tests must then fail (DID NOT RAISE).
    Never set it anywhere else."""
    if os.environ.get("CI_MUTATION_DROP_EXCLUDE"):
        from django.db import connection

        with django_db_blocker.unblock(), connection.cursor() as c:
            c.execute(
                "ALTER TABLE khetisadhan_booking DROP CONSTRAINT booking_no_overlap_when_confirmed"
            )


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    """Throttle counters live in the cache and would otherwise leak between tests."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()
