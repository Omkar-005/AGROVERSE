"""Contact phone (for payments only) and the order advance.

Presence before absence: every "the phone is not there" check first proves it is there for the
party who may see it, so an empty response cannot pass.
"""

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from core.models import FarmerProfile
from core.phone import normalize_contact_phone
from kisanmandi import services
from kisanmandi.models import Order

from .conftest import client_for
from .factories import UserFactory
from .test_kisanmandi import make_listing

pytestmark = pytest.mark.django_db

PHONE = "9876543210"
ORDERS = "/api/v1/market/orders/"


def confirm(client, oid, pct=None):
    body = {} if pct is None else {"advance_percent": pct}
    return client.post(f"{ORDERS}{oid}/confirm/", body, format="json")


def placed(quantity="4", price="1900.00", phone=PHONE):
    listing = make_listing(quantity="10", price=price)
    if phone:
        FarmerProfile.objects.filter(pk=listing.farmer_id).update(contact_phone=phone)
    buyer = UserFactory(role_code="agri_buyer")
    bc, fc = client_for(buyer), client_for(listing.farmer.user)
    r = bc.post(ORDERS, {"listing": str(listing.pk), "quantity": quantity}, format="json")
    assert r.status_code == 201, r.content
    return listing, bc, fc, r.json()["id"]


# ---- phone: validation --------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    ["9876543210", "+91 98765 43210", "+91-9876543210", "98765-43210", " 9876543210 "],
)
def test_indian_mobile_numbers_are_accepted_and_stored_as_ten_digits(raw):
    assert normalize_contact_phone(raw) == PHONE


@pytest.mark.parametrize(
    "raw", ["", "12345", "5876543210", "98765432100", "+9198765432", "abcdefghij", "+1 9876543210"]
)
def test_other_numbers_are_refused(raw):
    assert normalize_contact_phone(raw) is None


def test_farmer_saves_and_reads_back_their_own_phone_but_blank_clears_it():
    farmer = FarmerProfile.objects.create(user=UserFactory(role_code="farmer"))
    c = client_for(farmer.user)
    r = c.patch("/api/v1/farmers/me/", {"contact_phone": "+91 98765 43210"}, format="json")
    assert r.status_code == 200, r.content
    assert r.json()["contact_phone"] == PHONE  # present, for its owner
    assert c.get("/api/v1/farmers/me/").json()["contact_phone"] == PHONE
    bad = c.patch("/api/v1/farmers/me/", {"contact_phone": "12345"}, format="json")
    assert bad.status_code == 400 and "contact_phone" in bad.json()
    assert c.patch("/api/v1/farmers/me/", {"contact_phone": ""}, format="json").status_code == 200
    assert c.get("/api/v1/farmers/me/").json()["contact_phone"] == ""


def test_the_database_itself_refuses_a_bad_phone():
    farmer = FarmerProfile.objects.create(user=UserFactory(role_code="farmer"))
    with pytest.raises(IntegrityError), transaction.atomic():
        FarmerProfile.objects.filter(pk=farmer.pk).update(contact_phone="123")


def test_other_users_never_see_a_farmers_phone_on_the_profile_endpoint():
    farmer = FarmerProfile.objects.create(user=UserFactory(role_code="farmer"), contact_phone=PHONE)
    own = client_for(farmer.user).get(f"/api/v1/farmers/{farmer.pk}/")
    assert own.status_code == 200 and own.json()["contact_phone"] == PHONE
    admin = client_for(UserFactory(role_code="platform_admin")).get(f"/api/v1/farmers/{farmer.pk}/")
    assert admin.status_code == 200 and "id" in admin.json()
    assert "contact_phone" not in admin.json()


# ---- phone: visibility to the buyer -------------------------------------------------------


def test_buyer_gets_the_phone_only_after_the_farmer_confirms_and_never_on_the_listing():
    listing, bc, fc, oid = placed()
    # present first: the farmer, a party, can see their own number on the order
    assert fc.get(f"{ORDERS}{oid}/").json()["seller_contact_phone"] == PHONE
    # then absent for the buyer while the order is pending
    pending = bc.get(f"{ORDERS}{oid}/")
    assert pending.status_code == 200 and pending.json()["status"] == "pending"
    assert pending.json()["seller_contact_phone"] is None
    assert PHONE not in pending.content.decode()
    assert PHONE not in bc.get(ORDERS).content.decode()
    # never on the listing, for anyone
    for client in (bc, fc):
        body = client.get(f"/api/v1/market/listings/{listing.pk}/")
        assert body.status_code == 200 and body.json()["id"] == str(listing.pk)
        assert PHONE not in body.content.decode()
    assert PHONE not in bc.get("/api/v1/market/listings/").content.decode()
    # after confirmation the buyer has it
    assert confirm(fc, oid).status_code == 200
    after = bc.get(f"{ORDERS}{oid}/").json()
    assert after["status"] == "confirmed" and after["seller_contact_phone"] == PHONE


def test_a_buyer_whose_order_was_cancelled_while_pending_never_sees_the_phone():
    _, bc, fc, oid = placed()
    assert fc.get(f"{ORDERS}{oid}/").json()["seller_contact_phone"] == PHONE
    assert bc.post(f"{ORDERS}{oid}/cancel/", {}, format="json").status_code == 200
    r = bc.get(f"{ORDERS}{oid}/").json()
    assert r["status"] == "cancelled" and r["seller_contact_phone"] is None


def test_no_phone_saved_means_null_not_an_error():
    _, bc, fc, oid = placed(phone="")
    assert confirm(fc, oid).status_code == 200
    r = bc.get(f"{ORDERS}{oid}/").json()
    assert r["status"] == "confirmed" and r["seller_contact_phone"] is None


# ---- advance: percentage and amount -------------------------------------------------------


def test_advance_defaults_to_zero_and_confirm_without_a_body_still_works():
    _, bc, fc, oid = placed()
    r = fc.post(f"{ORDERS}{oid}/confirm/")
    assert r.status_code == 200
    assert r.json()["advance_percent"] == 0 and r.json()["advance_amount"] == "0.00"


@pytest.mark.parametrize("pct,expected", [(0, "0.00"), (20, "1520.00"), (50, "3800.00")])
def test_advance_is_computed_server_side_from_the_total(pct, expected):
    _, bc, fc, oid = placed()  # 4 x 1900 = 7600
    r = confirm(fc, oid, pct)
    assert r.status_code == 200, r.content
    assert r.json()["total_amount"] == "7600.00"  # present first
    assert r.json()["advance_percent"] == pct and r.json()["advance_amount"] == expected
    order = Order.objects.get(pk=oid)
    assert order.advance_percent == pct and order.advance_amount == Decimal(expected)


@pytest.mark.parametrize("bad", [-1, 51, 100, 7.5, "abc"])
def test_advance_below_zero_or_above_fifty_or_not_whole_is_refused(bad):
    _, bc, fc, oid = placed()
    r = confirm(fc, oid, bad)
    assert r.status_code == 400, r.content
    assert Order.objects.get(pk=oid).status == "pending"  # nothing was confirmed


def test_the_buyer_cannot_set_an_advance_by_confirming():
    _, bc, fc, oid = placed()
    assert confirm(bc, oid, 10).status_code == 403
    assert Order.objects.get(pk=oid).advance_percent == 0


@pytest.mark.parametrize(
    "total,pct,expected",
    [
        ("1000.05", 33, "330.02"),  # 330.0165 -> 330.02
        ("0.05", 10, "0.01"),  # 0.005 rounds half up
        ("333.33", 50, "166.67"),  # 166.665 -> 166.67
        ("7600.00", 20, "1520.00"),
    ],
)
def test_advance_rounds_half_up_to_two_decimals_in_decimal(total, pct, expected):
    got = services.advance_for(Decimal(total), pct)
    assert isinstance(got, Decimal) and got == Decimal(expected)


def test_the_database_refuses_an_advance_percentage_outside_0_to_50():
    _, bc, fc, oid = placed()
    for bad in (-1, 51):
        with pytest.raises(IntegrityError), transaction.atomic():
            Order.objects.filter(pk=oid).update(advance_percent=bad)


# ---- advance received ---------------------------------------------------------------------


def test_advance_received_is_farmer_only_once_and_refused_when_there_is_no_advance():
    _, bc, fc, oid = placed()
    url = f"{ORDERS}{oid}/advance-received/"
    # before confirmation: refused
    assert fc.post(url).status_code == 409
    assert confirm(fc, oid, 20).status_code == 200
    # the buyer cannot mark their own advance as received
    assert bc.post(url).status_code == 403
    assert Order.objects.get(pk=oid).advance_received_at is None
    # a stranger gets 404
    assert client_for(UserFactory(role_code="farmer")).post(url).status_code == 404
    ok = fc.post(url)
    assert ok.status_code == 200 and ok.json()["advance_received_at"] is not None
    again = fc.post(url)
    assert again.status_code == 409 and again.json()["code"] == "advance_already_received"


def test_advance_received_is_refused_when_the_advance_is_zero():
    _, bc, fc, oid = placed()
    assert confirm(fc, oid, 0).status_code == 200
    r = fc.post(f"{ORDERS}{oid}/advance-received/")
    assert r.status_code == 400 and r.json()["code"] == "advance_none"
    assert Order.objects.get(pk=oid).advance_received_at is None


def test_advance_received_retry_with_the_same_key_replays_the_first_answer():
    _, bc, fc, oid = placed()
    assert confirm(fc, oid, 10).status_code == 200
    url = f"{ORDERS}{oid}/advance-received/"
    first = fc.post(url, HTTP_IDEMPOTENCY_KEY="adv-key-1")
    assert first.status_code == 200
    second = fc.post(url, HTTP_IDEMPOTENCY_KEY="adv-key-1")  # the connection dropped; retry
    assert second.status_code == 200 and second.headers.get("Idempotent-Replay") == "true"
    assert second.json()["advance_received_at"] == first.json()["advance_received_at"]


def test_the_database_refuses_a_received_advance_when_there_is_no_advance():
    _, bc, fc, oid = placed()
    from django.utils import timezone

    with pytest.raises(IntegrityError), transaction.atomic():
        Order.objects.filter(pk=oid).update(advance_received_at=timezone.now())


# ---- login never takes a phone ------------------------------------------------------------


def test_sign_in_neither_accepts_nor_returns_a_phone_number():
    from rest_framework.test import APIClient

    from core import pin as pinmod

    user = UserFactory(role_code="farmer", username="phone_probe")
    FarmerProfile.objects.create(user=user, contact_phone=PHONE)
    pinmod.set_pin(user, "482915")
    user.save()
    c = APIClient()
    login = "/api/v1/auth/pin-login/"
    # present first: the normal sign-in works and returns a real session
    ok = c.post(login, {"username": "phone_probe", "pin": "482915"}, format="json")
    assert ok.status_code == 200 and ok.json()["access"]
    body = ok.content.decode()
    assert PHONE not in body and "contact_phone" not in body and "phone" not in ok.json()["user"]
    # a phone is not an identity, with or without a username beside it
    for payload in ({"phone": PHONE, "pin": "482915"}, {"username": PHONE, "pin": "482915"}):
        r = c.post(login, payload, format="json")
        assert r.status_code in (400, 401) and "access" not in r.content.decode()
    for path in ("/api/v1/auth/otp/request/", "/api/v1/auth/otp/verify/"):
        assert c.post(path, {"phone": PHONE}, format="json").status_code == 404


# ---- dispatch needs transport details ------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"transporter": "", "vehicle_number": ""},
        {"transporter": "Patil Transport"},
        {"vehicle_number": "MH15AB1234"},
        {"transporter": "   ", "vehicle_number": "  "},
    ],
)
def test_dispatch_without_transporter_and_vehicle_number_is_refused(body):
    _, bc, fc, oid = placed()
    assert (
        confirm(fc, oid).status_code == 200
    )  # present first: a confirmed order, ready to dispatch
    url = f"{ORDERS}{oid}/dispatch/"
    r = fc.post(url, body, format="json")
    assert r.status_code == 400 and r.json()["code"] == "dispatch_details_required", r.content
    order = Order.objects.get(pk=oid)
    assert order.status == "confirmed" and not hasattr(order, "delivery")


def test_dispatch_with_both_details_works_and_stores_them_trimmed():
    _, bc, fc, oid = placed()
    assert confirm(fc, oid).status_code == 200
    body = {"transporter": "  Patil Transport ", "vehicle_number": " MH15AB1234 "}
    r = fc.post(f"{ORDERS}{oid}/dispatch/", body, format="json")
    assert r.status_code == 200 and r.json()["status"] == "dispatched"
    assert r.json()["delivery"]["transporter"] == "Patil Transport"
    assert r.json()["delivery"]["vehicle_number"] == "MH15AB1234"
