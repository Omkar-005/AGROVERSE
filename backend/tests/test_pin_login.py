"""Username + 6 digit PIN sign-in: registration, daily login, lockout, reset, demo accounts.

Presence before absence: every "nothing leaked" check first asserts that there was something to
look at (log lines, a response body, a stored hash).
"""

import logging
from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone

from core import pin as pinmod
from core.models import User

from .conftest import client_for, last_otp
from .factories import UserFactory
from .test_auth import NORMALISED, PHONE, register

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/pin-login/"
SET = "/api/v1/auth/set-credentials/"
PIN = "482915"


def sign_in(client, username="asha_k", pin=PIN):
    return client.post(LOGIN, {"username": username, "pin": pin}, format="json")


def wrong(pin=PIN):
    return "135792" if pin != "135792" else "246801"


@pytest.fixture
def account(client):
    assert register(client).status_code == 201
    return User.objects.get(phone=NORMALISED)


# ---- registration -------------------------------------------------------------------------


def test_registration_stores_a_lowercase_username_and_a_hashed_pin(client):
    r = register(client, username="  Asha_K ")
    assert r.status_code == 201, r.content
    assert r.data["user"]["username"] == "asha_k"
    user = User.objects.get(phone=NORMALISED)
    # the test settings use a fast hasher; what matters is "algorithm$salt$hash", never the raw PIN
    assert user.password.count("$") >= 2 and PIN not in user.password
    assert user.check_password(PIN)
    assert "pin" not in r.data["user"] and "password" not in r.data["user"]


def test_username_is_unique_ignoring_case(client):
    assert register(client).status_code == 201
    r = register(client, phone="9876543211", username="ASHA_K")
    # the second phone's code was sent to a different number
    assert r.status_code in (400, 409)


def test_taken_username_is_409_and_does_not_burn_the_code(client):
    assert register(client).status_code == 201
    client.post("/api/v1/auth/otp/request/", {"phone": "9876543211"}, format="json")
    code = last_otp("+919876543211")
    body = {
        "phone": "9876543211", "otp": code, "name": "B", "role": "farmer",
        "username": "asha_k", "pin": "739402",
    }  # fmt: skip
    r = client.post("/api/v1/auth/register/", body, format="json")
    assert r.status_code == 409 and r.data["code"] == "username_taken"
    body["username"] = "bala_p"
    again = client.post("/api/v1/auth/register/", body, format="json")
    assert again.status_code == 201, again.content  # the same code still works


@pytest.mark.parametrize(
    "name", ["ab", "has space", "bad-dash", "ਪੰਜਾਬ", "राजू पाटील", "admin", "demo_x", "a" * 40]
)
def test_any_text_is_a_valid_username(client, name):
    r = register(client, username=name)
    assert r.status_code == 201, r.content
    assert r.data["user"]["username"] == " ".join(name.split()).lower()
    assert sign_in(client, name).status_code == 200  # and it signs in with the same text


@pytest.mark.parametrize("name", ["", "   ", "a" * 41])
def test_only_empty_or_too_long_usernames_are_refused(client, name):
    r = register(client, username=name)
    assert r.status_code == 400, r.content
    assert not User.objects.exists()


@pytest.mark.parametrize(
    "bad",
    ["123456", "111111", "000000", "654321", "121212", "123123", "98765", "12ab56", "9876543"],
)
def test_trivial_or_malformed_pins_are_refused(client, bad):
    r = register(client, pin=bad)
    assert r.status_code == 400, r.content
    assert not User.objects.exists()


def test_a_pin_taken_from_the_users_own_phone_is_refused(client):
    # the phone is 9876543210; "765432" sits inside it
    r = register(client, pin="765432")
    assert r.status_code == 400 and r.data["code"] == "weak_pin"


def test_the_database_itself_refuses_a_second_user_with_the_same_username():
    """The unique index, not the app check, decides a race between two registrations."""
    role = UserFactory(role_code="farmer").role
    User.objects.create_user("+919000099991", role.code, username="racer")
    assert User.objects.filter(username="racer").count() == 1  # presence first
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("+919000099992", role.code, username="racer")
    assert User.objects.filter(username="racer").count() == 1


# ---- daily sign-in ------------------------------------------------------------------------


def test_sign_in_with_username_and_pin_and_no_phone(client, account):
    fresh = type(client)()
    r = sign_in(fresh, "ASHA_K")
    assert r.status_code == 200, r.content
    assert {"access", "refresh"} <= r.data.keys()
    assert r.data["user"]["role"] == "farmer"
    fresh.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    assert fresh.get("/api/v1/auth/me/").status_code == 200


def test_unknown_username_and_wrong_pin_look_identical(client, account):
    a = sign_in(client, "nobody_here")
    b = sign_in(client, "asha_k", wrong())
    assert a.status_code == b.status_code == 401
    assert a.content and a.content == b.content  # presence first: both bodies are non-empty


def test_five_wrong_pins_lock_the_account_even_for_the_right_pin(client, account):
    for _ in range(4):
        assert sign_in(client, pin=wrong()).status_code == 401
    fifth = sign_in(client, pin=wrong())
    assert fifth.status_code == 429 and fifth.data["code"] == "account_locked"
    assert int(fifth["Retry-After"]) > 0
    locked = sign_in(client, pin=PIN)  # the right PIN is refused while locked
    assert locked.status_code == 429
    account.refresh_from_db()
    assert account.pin_locked_until is not None


def test_the_lock_expires_and_a_good_sign_in_resets_the_counter(client, account):
    for _ in range(5):
        sign_in(client, pin=wrong())
    User.objects.filter(pk=account.pk).update(
        pin_locked_until=timezone.now() - timedelta(seconds=1)
    )
    assert sign_in(client).status_code == 200
    account.refresh_from_db()
    assert account.failed_pin_attempts == 0 and account.pin_locked_until is None


def test_failures_below_the_limit_are_forgotten_after_a_good_sign_in(client, account):
    for _ in range(3):
        sign_in(client, pin=wrong())
    account.refresh_from_db()
    assert account.failed_pin_attempts == 3
    assert sign_in(client).status_code == 200
    account.refresh_from_db()
    assert account.failed_pin_attempts == 0


def test_staff_cannot_use_pin_login(client):
    staff = User.objects.create_superuser("+919000011111", password="482915")
    staff.username = "boss_user"
    staff.save(update_fields=["username"])
    assert staff.check_password("482915")  # the PIN is valid, only the route is refused
    assert sign_in(client, "boss_user", "482915").status_code == 401


def test_an_account_without_a_pin_cannot_sign_in(client):
    UserFactory(role_code="farmer", phone="+919000022222", username="nopin_user")
    assert sign_in(client, "nopin_user", "482915").status_code == 401


def test_the_pin_never_appears_in_logs_responses_or_audit(client, caplog):
    with caplog.at_level(logging.DEBUG):
        reg = register(client)
        bad = sign_in(client, pin=wrong())
        good = sign_in(client)
    assert len(caplog.records) > 0  # presence: something was logged
    assert reg.content and bad.content and good.content
    text = caplog.text + reg.content.decode() + bad.content.decode() + good.content.decode()
    assert PIN not in text and wrong() not in text


# ---- set / reset credentials --------------------------------------------------------------


def test_an_older_account_sets_username_and_pin_once(client):
    user = UserFactory(role_code="farmer", phone="+919000033333", username=None)
    c = client_for(user)
    r = c.post(SET, {"username": "old_timer", "pin": "573920"}, format="json")
    assert r.status_code == 200, r.content
    user.refresh_from_db()
    assert user.username == "old_timer" and user.check_password("573920")
    again = c.post(SET, {"username": "other_name", "pin": "573920"}, format="json")
    assert again.status_code == 400 and again.data["code"] == "username_locked"


def test_set_credentials_requires_a_username_for_an_account_without_one():
    user = UserFactory(role_code="farmer", phone="+919000044444", username=None)
    r = client_for(user).post(SET, {"pin": "573920"}, format="json")
    assert r.status_code == 400 and r.data["code"] == "username_required"


def test_set_credentials_needs_a_signed_in_user(client):
    assert (
        client.post(SET, {"username": "someone", "pin": "573920"}, format="json").status_code == 401
    )


def test_forgot_pin_needs_the_phone_otp_then_unlocks_the_account(client, account):
    for _ in range(5):
        sign_in(client, pin=wrong())
    assert sign_in(client).status_code == 429
    # reset: prove the phone with a code (the existing login endpoint), then choose a new PIN
    client.post("/api/v1/auth/otp/request/", {"phone": PHONE}, format="json")
    r = client.post(
        "/api/v1/auth/login/", {"phone": PHONE, "otp": last_otp(NORMALISED)}, format="json"
    )
    assert r.status_code == 200, r.content
    c = client_for(User.objects.get(phone=NORMALISED))
    assert c.post(SET, {"pin": "906417"}, format="json").status_code == 200
    assert sign_in(client, pin="906417").status_code == 200
    assert sign_in(client, pin=PIN).status_code == 401  # the old PIN is dead


def test_set_credentials_is_retry_safe(account):
    c = client_for(account)
    key = {"HTTP_IDEMPOTENCY_KEY": "set-1"}
    a = c.post(SET, {"pin": "906417"}, format="json", **key)
    b = c.post(SET, {"pin": "906417"}, format="json", **key)
    assert a.status_code == 200 and b.status_code == 200 and b["Idempotent-Replay"] == "true"


# ---- demo accounts ------------------------------------------------------------------------


def make_demo(role="farmer", n=1):
    return UserFactory(
        role_code=role, phone=f"+9190000{n:05d}", username=f"demo_{role[:4]}_{n}", is_demo_data=True
    )


def test_demo_accounts_are_hidden_and_the_demo_pin_refused_by_default(client):
    make_demo()
    assert client.get("/api/v1/auth/demo-accounts/").status_code == 404
    assert sign_in(client, "demo_farm_1", "246810").status_code == 401


@override_settings(DEMO_LOGIN_ENABLED=True, DEMO_LOGIN_PIN="246810")
def test_demo_login_works_for_demo_users_only_while_enabled(client, account):
    make_demo("farmer", 1)
    make_demo("farmer", 2)
    make_demo("farmer", 3)
    listing = client.get("/api/v1/auth/demo-accounts/")
    assert listing.status_code == 200
    assert len(listing.data["accounts"]) == 2  # at most two per role
    assert all(a["username"].startswith("demo_") for a in listing.data["accounts"])
    assert sign_in(client, "demo_farm_1", "246810").status_code == 200
    # the shared PIN opens nothing that belongs to a real person
    assert sign_in(client, "asha_k", "246810").status_code == 401
    assert sign_in(client, "demo_farm_1", wrong("246810")).status_code == 401


@override_settings(DEMO_LOGIN_ENABLED=True)
def test_staff_demo_users_are_never_listed_or_accepted(client):
    staff = make_demo("farmer", 9)
    staff.is_staff = True
    staff.save(update_fields=["is_staff"])
    r = client.get("/api/v1/auth/demo-accounts/")
    assert r.status_code == 200 and r.data["accounts"] == []
    assert sign_in(client, staff.username, "246810").status_code == 401


# ---- unit guards --------------------------------------------------------------------------


def test_pin_problem_accepts_a_good_pin_and_username_problem_accepts_a_good_name():
    assert pinmod.pin_problem("482915", "+919876543210") is None
    assert pinmod.username_problem("asha_k") is None
