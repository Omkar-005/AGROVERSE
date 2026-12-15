"""D2: every KisanMandi mutation is retry-safe. A resent request with the same Idempotency-Key
returns the first outcome and changes nothing a second time."""

import pytest

from core.models import Payment
from kisanmandi.models import Offer, Order

from .conftest import client_for
from .test_kisanmandi import _confirmed_order, buyer, make_listing

URL = "/api/v1/market"


def key(k):
    return {"HTTP_IDEMPOTENCY_KEY": k}


@pytest.mark.django_db
def test_retried_order_creation_makes_one_order_and_replays_the_first_response():
    listing = make_listing(quantity="10")
    bc = client_for(buyer())
    body = {"listing": str(listing.pk), "quantity": "4"}
    first = bc.post(f"{URL}/orders/", body, format="json", **key("order-1"))
    second = bc.post(f"{URL}/orders/", body, format="json", **key("order-1"))
    assert first.status_code == 201, first.content
    assert Order.objects.count() == 1  # something was created, and only once
    assert second.status_code == 201
    assert second["Idempotent-Replay"] == "true"
    assert second.json()["id"] == first.json()["id"]
    # a different key is a different action
    third = bc.post(f"{URL}/orders/", body, format="json", **key("order-2"))
    assert third.status_code == 201 and Order.objects.count() == 2


@pytest.mark.django_db
def test_retried_offer_and_listing_creation_are_not_duplicated():
    listing = make_listing(quantity="10")
    bc = client_for(buyer())
    offer = {"listing": str(listing.pk), "quantity": "2", "price_per_unit": "18.00"}
    a = bc.post(f"{URL}/offers/", offer, format="json", **key("offer-1"))
    b = bc.post(f"{URL}/offers/", offer, format="json", **key("offer-1"))
    assert a.status_code == 201, a.content
    assert b.status_code == 201 and b["Idempotent-Replay"] == "true"
    assert Offer.objects.count() == 1  # without the key this would be 409 offer_already_open


@pytest.mark.django_db
def test_a_retried_confirm_gets_the_first_answer_not_a_409():
    listing = make_listing(quantity="10")
    bc, fc = client_for(buyer()), client_for(listing.farmer.user)
    oid = bc.post(
        f"{URL}/orders/", {"listing": str(listing.pk), "quantity": "4"}, format="json"
    ).json()["id"]
    first = fc.post(f"{URL}/orders/{oid}/confirm/", **key("confirm-1"))
    again = fc.post(f"{URL}/orders/{oid}/confirm/", **key("confirm-1"))
    assert first.status_code == 200
    assert again.status_code == 200 and again["Idempotent-Replay"] == "true"
    listing.refresh_from_db()
    assert str(listing.committed_quantity) == "4.000"  # reserved once, not twice
    # no key: the old behaviour stands
    assert fc.post(f"{URL}/orders/{oid}/confirm/").status_code == 409


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_a_retried_payment_declaration_is_recorded_once():
    oid, bc, _ = _confirmed_order(quantity="5", price="20.00")  # total 100.00
    body = {"amount": "40.00", "method": "cash"}
    a = bc.post(f"{URL}/orders/{oid}/payments/", body, format="json", **key("pay-1"))
    b = bc.post(f"{URL}/orders/{oid}/payments/", body, format="json", **key("pay-1"))
    assert a.status_code == 201, a.content
    assert b.status_code == 201 and b["Idempotent-Replay"] == "true"
    assert Payment.objects.count() == 1  # without the key the second would be recorded as 80.00


@pytest.mark.django_db
def test_a_failed_request_does_not_burn_the_key():
    listing = make_listing(quantity="10")
    bc = client_for(buyer())
    bad = bc.post(
        f"{URL}/orders/",
        {"listing": str(listing.pk), "quantity": "999"},
        format="json",
        **key("retry-after-fix"),
    )
    assert bad.status_code >= 400
    assert Order.objects.count() == 0
    good = bc.post(
        f"{URL}/orders/",
        {"listing": str(listing.pk), "quantity": "3"},
        format="json",
        **key("retry-after-fix"),
    )
    assert good.status_code == 201 and "Idempotent-Replay" not in good
