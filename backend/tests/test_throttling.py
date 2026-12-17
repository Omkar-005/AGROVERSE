"""Per-source rate limits on the unauthenticated endpoints, and the health check.

The per-ACCOUNT protection is the PIN lockout in core/pin.py. That leaves one hole open: a single
source walking a list of usernames, a few guesses each, never trips a per-account lockout. These
tests cover the per-source ceiling that closes it on sign-in and on account creation, and check
that the two protections are independent.

Two things make these tests trustworthy rather than decorative:

  * Each test uses its own source address, because throttle tallies are cached per source and a
    test that inherits another's tally proves nothing.
  * Rates are changed by patching the dict the throttle actually reads. Going through Django
    settings does NOT work here - `SimpleRateThrottle.THROTTLE_RATES` is bound to the rates dict
    at import time, so `override_settings` plus `api_settings.reload()` leaves the throttle using
    the rates the process started with, and the test passes while exercising nothing. Every test
    asserts the override landed before trusting any 429 that follows.
"""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from core.models import User

pytestmark = pytest.mark.django_db

REGISTER_URL = "/api/v1/auth/register/"
LOGIN_URL = "/api/v1/auth/pin-login/"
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


def register(client, n):
    return client.post(
        REGISTER_URL,
        {"name": "T", "role": "farmer", "username": f"thr_user_{n}", "pin": "482915"},
        format="json",
    )


def sign_in(client, username, pin="482915"):
    return client.post(LOGIN_URL, {"username": username, "pin": pin}, format="json")


def test_one_source_cannot_create_accounts_without_limit():
    client = client_from("203.0.113.10")
    with rates(register="3/min"):
        assert_rate("register", "3/min")
        statuses = [register(client, i).status_code for i in range(5)]

    # The first three must genuinely have succeeded, or a 429 after them would prove nothing.
    assert statuses[:3] == [201, 201, 201], statuses
    assert statuses[3:] == [429, 429], statuses
    assert User.objects.count() == 3


def test_a_second_source_is_unaffected_by_the_first():
    """Throttling one caller must not lock everyone else out."""
    first = client_from("203.0.113.12")
    other = client_from("203.0.113.13")
    with rates(register="2/min"):
        assert_rate("register", "2/min")
        allowed = [register(first, i).status_code for i in range(2)]
        blocked = register(first, 90).status_code
        elsewhere = register(other, 91).status_code

    assert allowed == [201, 201]
    assert blocked == 429
    assert elsewhere == 201


def test_sign_in_attempts_from_one_source_are_capped():
    """Guessing PINs across many usernames is throttled, though no single account is hammered."""
    client = client_from("203.0.113.14")
    with rates(pin_login="2/min"):
        assert_rate("pin_login", "2/min")
        attempts = [sign_in(client, f"nobody_{i}").status_code for i in range(3)]

    # The first two are rejected on the credentials, not the rate: that is what makes the third a
    # limit rather than just another rejection.
    assert attempts[0] == 401 and attempts[1] == 401, attempts
    assert attempts[2] == 429, attempts


def test_the_per_account_lockout_applies_when_the_per_source_limit_is_generous():
    """The two protections are independent: this 429 comes from core/pin.py, not the throttle."""
    client = client_from("203.0.113.15")
    assert register(client, 1).status_code == 201
    with rates(pin_login="100/min"):
        assert_rate("pin_login", "100/min")
        statuses = [sign_in(client, "thr_user_1", "135792").status_code for _ in range(6)]

    assert statuses[:4] == [401] * 4, statuses
    assert statuses[4] == 429 and statuses[5] == 429, statuses
    assert User.objects.get(username="thr_user_1").pin_locked_until is not None


def test_a_generous_limit_never_gets_in_an_honest_callers_way():
    """The mirror of the tests above: at the real rate, ordinary use is never blocked."""
    client = client_from("203.0.113.16")
    with rates(register="60/min"):
        assert_rate("register", "60/min")
        statuses = [register(client, 100 + i).status_code for i in range(10)]
    assert statuses == [201] * 10, statuses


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


class TestProductionSettings:
    """What production settings do, checked the only way that is honest: in a fresh process.

    Reloading `config.settings.prod` in-process does not work. CACHES is built in `base` from
    CACHE_URL at import time, and `from .base import *` re-binds from the module already in
    sys.modules, so a reload leaves prod looking at the cache the test process started with -
    which is how a test of "production refuses a per-process cache" can fail while the rule is
    perfectly correct. A subprocess has no such history, and it is also exactly how the setting
    behaves on a real boot.

    The three refusals (dev key, wildcard host, per-process cache) are exercised the same way in
    the `production` CI job, which then goes on to boot the real stack.
    """

    @staticmethod
    def in_fresh_process(code: str, **environment) -> subprocess.CompletedProcess:
        env = {
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "config.settings.prod",
            "DJANGO_SECRET_KEY": "x" * 64,
            "DJANGO_ALLOWED_HOSTS": "agroverse.test",
            "CACHE_URL": "redis://valkey:6379/1",
            **environment,
        }
        return subprocess.run(
            [sys.executable, "-c", code],
            env=env,
            cwd=Path(__file__).resolve().parent.parent,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_the_health_check_is_exempt_from_the_https_redirect(self):
        """Otherwise every probe gets a 301 and the service is never marked healthy.

        A load balancer and Docker's own HEALTHCHECK probe over plain HTTP from inside the
        network. With SECURE_SSL_REDIRECT on and no exemption they get a 301, never a 200, and
        the container is restarted for ever while being perfectly fine. CI caught this by
        booting the real stack; this test is so it cannot come back.
        """
        result = self.in_fresh_process(
            "import re, django; django.setup();"
            "from django.conf import settings as s;"
            "print('REDIRECT', s.SECURE_SSL_REDIRECT);"
            "print('HEALTHZ', any(re.compile(p).match('api/v1/healthz/')"
            " for p in s.SECURE_REDIRECT_EXEMPT));"
            "print('OTHER', any(re.compile(p).match('api/v1/farmers/me/')"
            " for p in s.SECURE_REDIRECT_EXEMPT))"
        )
        assert result.returncode == 0, result.stderr
        assert "REDIRECT True" in result.stdout, result.stdout
        assert "HEALTHZ True" in result.stdout, result.stdout
        # An exemption matching the whole site would satisfy the line above while turning the
        # redirect off entirely.
        assert "OTHER False" in result.stdout, result.stdout

    def test_a_good_environment_starts(self):
        """Presence before absence: the refusals below mean nothing if nothing is accepted."""
        result = self.in_fresh_process(
            "import django; django.setup();"
            "from django.conf import settings as s;"
            "print('DEBUG', s.DEBUG, 'HOSTS', s.ALLOWED_HOSTS, 'HSTS', s.SECURE_HSTS_SECONDS)"
        )
        assert result.returncode == 0, result.stderr
        assert "DEBUG False" in result.stdout
        assert "HSTS 31536000" in result.stdout

    def test_the_api_answers_json_only_not_the_browsable_page(self):
        """Presence first: the health route must answer at all, in JSON, before 'no HTML' counts."""
        result = self.in_fresh_process(
            "import django; django.setup();"
            "from django.conf import settings as s;"
            "from django.test import Client;"
            "print('RENDERERS', s.REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES']);"
            "r = Client(HTTP_HOST='agroverse.test', secure=True).get("
            "'/api/v1/healthz/', HTTP_ACCEPT='text/html');"
            "print('CT', r['Content-Type']);"
            "print('HTML', b'Django REST framework' in r.content)",
            DATABASE_URL="sqlite://:memory:",
        )
        assert result.returncode == 0, result.stderr
        assert "JSONRenderer" in result.stdout, result.stdout
        assert "CT application/json" in result.stdout, result.stdout
        assert "HTML False" in result.stdout, result.stdout

    @pytest.mark.parametrize(
        ("field", "value", "message"),
        [
            ("DJANGO_SECRET_KEY", "insecure-dev-key-change-me-0123456789abcdef", "SECRET_KEY"),
            ("DJANGO_SECRET_KEY", "short", "SECRET_KEY"),
            ("DJANGO_ALLOWED_HOSTS", "*", "ALLOWED_HOSTS"),
            ("CACHE_URL", "locmemcache://whatever", "CACHE_URL"),
        ],
    )
    def test_production_refuses_to_start_on_a_bad_configuration(self, field, value, message):
        result = self.in_fresh_process("import django; django.setup()", **{field: value})
        assert result.returncode != 0, f"{field}={value} was accepted"
        assert message in result.stderr, result.stderr
