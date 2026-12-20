"""Username + 6 digit PIN: registration, sign-in, lockout, change PIN, admin reset, demo accounts.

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
from core.models import AuditLog, Notification, User

from .conftest import client_for, drain
from .factories import UserFactory
from .test_auth import register

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/pin-login/"
CHANGE = "/api/v1/auth/change-pin/"
RESET = "/api/v1/auth/reset-pin/"
PIN = "482915"


def sign_in(client, username="asha_k", pin=PIN):
    return client.post(LOGIN, {"username": username, "pin": pin}, format="json")


def wrong(pin=PIN):
    return "135792" if pin != "135792" else "246801"


@pytest.fixture
def account(client):
    assert register(client).status_code == 201
    return User.objects.get(username="asha_k")


# ---- registration -------------------------------------------------------------------------


def test_registration_stores_a_lowercase_username_and_a_hashed_pin(client):
    r = register(client, username="  Asha_K ")
    assert r.status_code == 201, r.content
    assert r.data["user"]["username"] == "asha_k"
    user = User.objects.get(username="asha_k")
    # the test settings use a fast hasher; what matters is "algorithm$salt$hash", never the raw PIN
    assert user.password.count("$") >= 2 and PIN not in user.password
    assert user.check_password(PIN)
    assert "pin" not in r.data["user"] and "password" not in r.data["user"]


def test_username_is_unique_ignoring_case(client):
    assert register(client).status_code == 201
    r = register(client, username="ASHA_K", name="Other")
    assert r.status_code == 409 and r.data["code"] == "username_taken"
    assert User.objects.count() == 1


def test_a_taken_username_can_be_retried_with_another_name(client):
    assert register(client).status_code == 201
    assert register(client, username="asha_k", name="B").status_code == 409
    assert register(client, username="bala_p", name="B").status_code == 201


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


def test_the_database_itself_refuses_a_second_user_with_the_same_username():
    """The unique index, not the app check, decides a race between two registrations."""
    role = UserFactory(role_code="farmer").role
    User.objects.create_user(None, role.code, username="racer")
    assert User.objects.filter(username="racer").count() == 1  # presence first
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(None, role.code, username="racer")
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
    UserFactory(role_code="farmer", username="nopin_user")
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


# ---- change PIN and admin reset -----------------------------------------------------------


def make_admin(username="the_admin"):
    admin = UserFactory(role_code="platform_admin", username=username)
    pinmod.set_pin(admin, "573920")
    admin.save()
    return admin


def test_a_signed_in_user_changes_their_pin(client, account):
    c = client_for(account)
    r = c.post(CHANGE, {"pin": "906417"}, format="json")
    assert r.status_code == 200, r.content
    assert sign_in(client, pin="906417").status_code == 200
    assert sign_in(client, pin=PIN).status_code == 401  # the old PIN is dead


def test_change_pin_refuses_a_weak_pin_and_needs_a_session(client, account):
    assert client_for(account).post(CHANGE, {"pin": "111111"}, format="json").status_code == 400
    assert client.post(CHANGE, {"pin": "906417"}, format="json").status_code == 401


def test_change_pin_is_retry_safe(account):
    c = client_for(account)
    key = {"HTTP_IDEMPOTENCY_KEY": "chg-1"}
    a = c.post(CHANGE, {"pin": "906417"}, format="json", **key)
    b = c.post(CHANGE, {"pin": "906417"}, format="json", **key)
    assert a.status_code == 200 and b.status_code == 200 and b["Idempotent-Replay"] == "true"


def test_admin_reset_gives_a_temporary_pin_that_must_be_changed(client, account):
    for _ in range(5):
        sign_in(client, pin=wrong())
    assert sign_in(client).status_code == 429  # locked out and "forgot" the PIN
    admin = client_for(make_admin())
    r = admin.post(RESET, {"username": "ASHA_K"}, format="json")
    assert r.status_code == 200, r.content
    temp = r.data["temporary_pin"]
    assert len(temp) == 6 and temp.isdigit() and pinmod.pin_problem(temp) is None
    assert r["Cache-Control"] == "no-store"
    assert sign_in(client, pin=PIN).status_code == 401  # the old PIN no longer works
    signed = sign_in(client, pin=temp)
    assert signed.status_code == 200 and signed.data["user"]["must_change_pin"] is True
    c = client_for(User.objects.get(username="asha_k"))
    done = c.post(CHANGE, {"pin": "906417"}, format="json")
    assert done.status_code == 200 and done.data["must_change_pin"] is False
    assert sign_in(client, pin=temp).status_code == 401  # the temporary PIN is single-purpose


def test_reset_is_audited_notified_and_the_temporary_pin_is_never_kept(client, account, caplog):
    with caplog.at_level(logging.DEBUG):
        r = client_for(make_admin()).post(RESET, {"username": "asha_k"}, format="json")
    temp = r.data["temporary_pin"]
    entry = AuditLog.objects.get(action="pin.reset")
    assert entry.reason_code == "SUPPORT_REQUEST" and str(entry.target_id) == str(account.pk)
    assert len(caplog.records) > 0 and entry.metadata is not None  # presence first
    assert temp not in caplog.text and temp not in str(entry.metadata)
    drain()  # nobody is told: the account holder cannot sign in to read it
    assert not Notification.objects.filter(recipient=account).exists()
    stored = User.objects.get(pk=account.pk).password
    assert temp not in stored


def test_only_a_platform_admin_can_reset_a_pin(client, account):
    other = UserFactory(role_code="agri_buyer", username="buyer_1")
    assert client_for(other).post(RESET, {"username": "asha_k"}, format="json").status_code == 403
    assert client.post(RESET, {"username": "asha_k"}, format="json").status_code == 401
    assert sign_in(client).status_code == 200  # nothing changed


def test_reset_refuses_unknown_staff_and_self(client):
    admin = make_admin()
    staff = User.objects.create_superuser("+919000011111", password="482915")
    staff.username = "boss_user"
    staff.save(update_fields=["username"])
    c = client_for(admin)
    for who in ("nobody_here", "boss_user", "the_admin"):
        r = c.post(RESET, {"username": who}, format="json")
        assert r.status_code == 404 and r.data["code"] == "user_not_found", who


# ---- demo accounts ------------------------------------------------------------------------


def make_demo(role="farmer", n=1):
    return UserFactory(role_code=role, username=f"demo_{role[:4]}_{n}", is_demo_data=True)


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


# ---- the demo platform admin ---------------------------------------------------------------


@override_settings(DEMO_LOGIN_ENABLED=True, DEMO_LOGIN_PIN="246810")
def test_a_demo_admin_is_listed_and_signs_in_but_reaches_only_demo_people(client):
    demo_admin = make_demo("platform_admin", 1)
    demo_target = make_demo("farmer", 1)
    real_target = UserFactory(role_code="farmer", username="real_farmer")
    listing = client.get("/api/v1/auth/demo-accounts/")
    assert listing.status_code == 200
    assert listing.data["accounts"], "nothing was listed, so the checks below would prove nothing"
    assert demo_admin.username in {a["username"] for a in listing.data["accounts"]}
    assert sign_in(client, demo_admin.username, "246810").status_code == 200
    c = client_for(demo_admin)
    # a demo person can be reset, a real person cannot
    assert c.post(RESET, {"username": demo_target.username}, format="json").status_code == 200
    refused = c.post(RESET, {"username": real_target.username}, format="json")
    assert refused.status_code == 404
    real_target.refresh_from_db()
    assert real_target.must_change_pin is False
    assert AuditLog.objects.filter(action="pin.reset").count() == 1


@override_settings(DEMO_LOGIN_ENABLED=True)
def test_a_demo_admin_cannot_open_a_real_farmers_document(farmer_a):
    from .test_documents import upload

    doc_id = upload(client_for(farmer_a.user)).data["id"]
    demo_admin = make_demo("platform_admin", 2)
    url = f"/api/v1/documents/{doc_id}/signed-url/?reason=KYC_REVIEW"
    assert farmer_a.user.is_demo_data is False
    assert client_for(demo_admin).get(url).status_code == 403
    assert not AuditLog.objects.filter(action="document.read").exists()
    assert not Notification.objects.filter(recipient=farmer_a.user).exists()
