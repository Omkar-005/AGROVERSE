"""Per-source rate limits on the unauthenticated endpoints, and the health check.

`core/otp.py` already caps codes per PHONE per hour and wrong attempts per challenge. That leaves
one hole open: a single source walking a list of numbers, one request each, never trips a
per-phone limit. These tests cover the per-source ceiling that closes it, and check that the two
protections are independent.

Two things make these tests trustworthy rather than decorative:

  * Each test uses its own source address, because throttle tallies are cached per source and a
    test that inherits another's tally proves nothing.
  * Rates are changed by patching the dict the throttle actually reads. Going through Django
    settings does NOT work here - `SimpleRateThrottle.THROTTLE_RATES` is bound to the rates dict
    at import time, so `override_settings` plus `api_settings.reload()` leaves the throttle using
    the rates the process started with, and the test passes while exercising nothing. Every test
    asserts the override landed before trusting any 429 that follows.
"""

from unittest.mock import patch

import pytest
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from core.models import OTPChallenge

pytestmark = pytest.mark.django_db

PHONE = "+919000000123"
OTP_URL = "/api/v1/auth/otp/request/"
LOGIN_URL = "/api/v1/auth/login/"
HEALTH_URL = "/api/v1/healthz/"


def client_from(ip: str) -> APIClient:
    """A client with its own source address, so one test cannot spend another's allowance."""
    client = APIClient()
    client.defaults["REMOTE_ADDR"] = ip
    return client


def rates(**overrides):
    """Lower the throttle rates for one block; patch.dict puts them back afterwards."""
    return patch.dict(SimpleRateThrottle.THROTTLE_RATES, overrides)


def assert_rate(scope: str, expected: str) -> None:
    """Presence before absence: prove the override reached the throttle before trusting a 429.

    Built with __new__ because SimpleRateThrottle.__init__ resolves the rate immediately and
    raises without a scope. This asks the real class, through the real lookup, what rate it would
    use - not what the test hoped it had set.
    """
    probe = SimpleRateThrottle.__new__(SimpleRateThrottle)
    probe.scope = scope
    actual = probe.get_rate()
    assert actual == expected, f"{scope} resolved to {actual}, not {expected}"


def request_otp(client, phone):
    return client.post(OTP_URL, {"phone": phone}, format="json")


def test_one_source_cannot_walk_a_list_of_phone_numbers():
    """The per-phone hourly cap does not stop this. The per-source scope does."""
    client = client_from("203.0.113.10")
    with rates(otp_request="3/min"):
        assert_rate("otp_request", "3/min")
        statuses = [request_otp(client, f"+9190000001{i:02d}").status_code for i in range(5)]

    # The first three must genuinely have succeeded, or a 429 after them would prove nothing.
    assert statuses[:3] == [202, 202, 202], statuses
    assert statuses[3:] == [429, 429], statuses


def test_a_second_source_is_unaffected_by_the_first():
    """Throttling one caller must not lock everyone else out."""
    first = client_from("203.0.113.12")
    other = client_from("203.0.113.13")
    with rates(otp_request="2/min"):
        assert_rate("otp_request", "2/min")
        allowed = [request_otp(first, f"+9190000004{i:02d}").status_code for i in range(2)]
        blocked = request_otp(first, "+919000000498").status_code
        elsewhere = request_otp(other, "+919000000499").status_code

    assert allowed == [202, 202]
    assert blocked == 429
    assert elsewhere == 202


def test_login_attempts_from_one_source_are_capped():
    """Guessing codes across many numbers is throttled, though no single number is hammered."""
    client = client_from("203.0.113.14")
    with rates(otp_verify="2/min"):
        assert_rate("otp_verify", "2/min")
        attempts = [
            client.post(
                LOGIN_URL, {"phone": f"+91900000030{i}", "otp": "000000"}, format="json"
            ).status_code
            for i in range(3)
        ]

    # The first two are rejected on the code, not the rate: that is what makes the third a limit
    # rather than just another rejection.
    assert attempts[0] in (400, 404), attempts
    assert attempts[1] in (400, 404), attempts
    assert attempts[2] == 429, attempts


def test_the_per_phone_cap_still_applies_when_the_per_source_limit_is_generous():
    """The two protections are independent: this 429 comes from core/otp.py, not the throttle."""
    client = client_from("203.0.113.15")
    with rates(otp_request="100/min"):
        assert_rate("otp_request", "100/min")
        statuses = [request_otp(client, PHONE).status_code for _ in range(6)]

    assert statuses[:5] == [202] * 5, statuses
    assert statuses[5] == 429, statuses
    assert OTPChallenge.objects.filter(phone=PHONE).count() == 5


def test_a_generous_limit_never_gets_in_an_honest_callers_way():
    """The mirror of the tests above: at the real rate, ordinary use is never blocked."""
    client = client_from("203.0.113.16")
    with rates(otp_request="60/min"):
        assert_rate("otp_request", "60/min")
        statuses = [request_otp(client, f"+9190000006{i:02d}").status_code for i in range(10)]
    assert statuses == [202] * 10, statuses


class TestHealth:
    def test_health_reports_the_database_and_the_cache(self):
        response = client_from("203.0.113.20").get(HEALTH_URL)
        assert response.status_code == 200
        assert response.data["status"] == "ok"
        assert response.data["checks"] == {"database": "ok", "cache": "ok"}

    def test_health_needs_no_token(self):
        """A load balancer has no credentials."""
        client = client_from("203.0.113.21")
        assert not client._credentials
        assert client.get(HEALTH_URL).status_code == 200

    def test_health_is_never_throttled(self):
        """A balancer polls every few seconds; rate-limiting it would take the service down."""
        client = client_from("203.0.113.22")
        with rates(anon="1/min"):
            assert_rate("anon", "1/min")
            statuses = [client.get(HEALTH_URL).status_code for _ in range(5)]
        assert statuses == [200] * 5, statuses
