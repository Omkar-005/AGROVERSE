"""Money: NUMERIC(12,2) everywhere, rounded once where first stored, compared exactly, and a total
that is split into parts always sums back to itself (the last part takes the remainder paisa)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.db.models import DecimalField

from core.models import Payable, Payment
from core.money import money, split_amount
from khetisadhan.models import Booking
from kisanmandi.models import Order

from .conftest import client_for
from .factories import FarmerProfileFactory
from .test_khetisadhan import TXN, at, make_crew, make_resource
from .test_kisanmandi import _confirmed_order

MONEY_FIELDS = {"rate", "total_price", "price_per_unit", "max_price_per_unit", "total_amount",
                "line_total", "amount"}  # fmt: skip


@pytest.mark.django_db
def test_every_money_column_is_numeric_12_2_and_nothing_stores_money_as_float():
    seen = []
    for model in apps.get_models():
        if model._meta.app_label not in {"core", "kisanmandi", "khetisadhan", "fasalmitra"}:
            continue
        for f in model._meta.get_fields():
            if getattr(f, "name", "") in MONEY_FIELDS:
                assert isinstance(f, DecimalField), f"{model.__name__}.{f.name} is not a Decimal"
                assert (f.max_digits, f.decimal_places) == (12, 2), f"{model.__name__}.{f.name}"
                seen.append((model._meta.db_table, f.column))
    assert len(seen) >= 8
    # and in the database itself, not only in the model definition
    with connection.cursor() as c:
        for table, column in seen:
            c.execute(
                "SELECT data_type, numeric_precision, numeric_scale FROM information_schema.columns"
                " WHERE table_name=%s AND column_name=%s",
                [table, column],
            )
            assert c.fetchone() == ("numeric", 12, 2), (table, column)


@pytest.mark.parametrize(
    ("total", "parts", "expected"),
    [
        ("100.00", 3, ["33.33", "33.33", "33.34"]),
        ("45.83", 3, ["15.27", "15.27", "15.29"]),
        ("0.10", 3, ["0.03", "0.03", "0.04"]),
        ("9333.33", 3, ["3111.11", "3111.11", "3111.11"]),
        ("50.00", 1, ["50.00"]),
    ],
)
def test_split_gives_the_remainder_paisa_to_the_last_part_and_always_sums_exactly(
    total, parts, expected
):
    got = split_amount(total, parts)
    assert [str(x) for x in got] == expected
    assert sum(got) == Decimal(total)  # exact, no tolerance


def test_money_rounds_half_up_once():
    assert money("45.8333333") == Decimal("45.83")
    assert money("0.005") == Decimal("0.01")
    assert money("0.004") == Decimal("0.00")


def _pay(client, path, amount, method="cash"):
    return client.post(path, {"amount": str(amount), "method": method}, format="json")


def _book_crew(rate="33.34", heads="1", hours=(24, 48)):
    crew = make_crew("15")
    crew.rate = Decimal(rate)
    crew.save()
    fc = client_for(FarmerProfileFactory().user)
    res = fc.post(
        "/api/v1/equipment/bookings/",
        {"resource": str(crew.pk), "starts_at": at(hours[0]).isoformat(),
         "ends_at": at(hours[1]).isoformat(), "quantity": heads},
        format="json",
    )  # fmt: skip
    assert res.status_code == 201, res.content
    return crew, fc, res.json()


# ---- billing unit: bill in the unit the resource is priced in, rounded up ----------------------


@TXN
def test_a_56_hour_crew_booking_bills_three_whole_days_not_2_333():
    crew, _, b = _book_crew(rate="400.00", heads="10", hours=(24, 80))  # 56 hours
    assert (b["billing_unit"], b["billed_units"]) == ("day", 3)
    assert b["total_price"] == "12000.00"  # 400 x 10 heads x 3 days, checkable by hand


@TXN
def test_per_hour_machinery_bills_whole_hours_rounded_up_and_per_day_whole_days():
    fc = client_for(FarmerProfileFactory().user)
    hourly = make_resource()  # 600.00 per hour
    r = fc.post(
        "/api/v1/equipment/bookings/",
        {"resource": str(hourly.pk), "starts_at": at(24).isoformat(),
         "ends_at": (at(24) + timedelta(minutes=90)).isoformat()},
        format="json",
    )  # fmt: skip
    assert (r.json()["billing_unit"], r.json()["billed_units"], r.json()["total_price"]) == (
        "hour",
        2,
        "1200.00",
    )  # 90 minutes bills 2 hours
    daily = make_resource(name="Daily tractor")
    daily.rate, daily.rate_unit = Decimal("5000.00"), "day"
    daily.save()
    r = fc.post(
        "/api/v1/equipment/bookings/",
        {"resource": str(daily.pk), "starts_at": at(24).isoformat(), "ends_at": at(49).isoformat()},
        format="json",
    )  # fmt: skip
    assert (r.json()["billed_units"], r.json()["total_price"]) == (2, "10000.00")  # 25 h -> 2 days


@TXN
def test_the_quote_endpoint_returns_the_figures_the_booking_will_charge():
    crew, fc, b = _book_crew(rate="400.00", heads="10", hours=(24, 80))
    q = fc.post(
        f"/api/v1/equipment/resources/{crew.pk}/quote/",
        {"starts_at": at(24).isoformat(), "ends_at": at(80).isoformat(), "quantity": "10"},
        format="json",
    )
    assert q.status_code == 200, q.content
    body = q.json()
    assert (body["billing_unit"], body["units"], body["hours"], body["heads"], body["rate"]) == (
        "day",
        3,
        "56",
        "10",
        "400.00",
    )
    assert body["total"] == b["total_price"] == "12000.00"


# ---- one ledger for orders and bookings, with the invariant in the database --------------------


def _raw_insert_payment(payable_id, user_id, amount):
    with transaction.atomic(), connection.cursor() as c:
        c.execute(
            "INSERT INTO core_payment (id, created_at, updated_at, is_demo_data, payable_id,"
            " amount, method, upi_reference, declared_by_id)"
            " VALUES (gen_random_uuid(), now(), now(), false, %s, %s, 'cash', '', %s)",
            [payable_id, amount, user_id],
        )


@TXN
def test_a_crew_booking_is_paid_in_three_instalments_that_close_it_exactly():
    crew, fc, b = _book_crew(rate="33.34", heads="1", hours=(24, 48))  # 1 day, 33.34 total
    assert b["total_price"] == "33.34"
    owner = client_for(crew.owner)
    assert owner.post(f"/api/v1/equipment/bookings/{b['id']}/approve/").status_code == 200
    path = f"/api/v1/equipment/bookings/{b['id']}/payments/"
    parts = split_amount(b["total_price"], 3)
    assert [str(p) for p in parts] == ["11.11", "11.11", "11.12"]
    for p in parts:
        assert _pay(fc, path, p).status_code == 201
    body = fc.get(f"/api/v1/equipment/bookings/{b['id']}/").json()
    assert (body["amount_declared"], body["amount_remaining"]) == ("33.34", "0.00")
    booking = Booking.objects.get(pk=b["id"])
    assert booking.payable.amount_paid == booking.total_price  # exact, no epsilon
    over = _pay(fc, path, "0.01")
    assert over.status_code == 409, over.content
    assert over.json()["code"] == "payment_exceeds_total"
    assert over.json()["params"] == {"declared": "33.34", "remaining": "0.00"}
    # the provider acknowledges each instalment; the booking then reads as paid
    assert body["payment_status"] == "unpaid"
    for row in body["payments"]:
        r = owner.post(
            f"/api/v1/equipment/bookings/{b['id']}/acknowledge-payment/",
            {"payment": row["id"]}, format="json",
        )  # fmt: skip
        assert r.status_code == 200, r.content
    assert r.json()["payment_status"] == "paid"


@TXN
def test_only_the_requester_pays_and_only_a_confirmed_booking_takes_payment():
    crew, fc, b = _book_crew(rate="33.34", heads="1", hours=(24, 48))
    path = f"/api/v1/equipment/bookings/{b['id']}/payments/"
    assert _pay(fc, path, "10.00").status_code == 409  # still only requested
    client_for(crew.owner).post(f"/api/v1/equipment/bookings/{b['id']}/approve/")
    stranger = client_for(FarmerProfileFactory().user)
    assert stranger.post(path, {"amount": "1.00", "method": "cash"}, format="json").status_code in (
        403, 404,
    )  # fmt: skip
    assert _pay(client_for(crew.owner), path, "1.00").status_code == 403  # the provider cannot pay


@TXN
def test_the_database_itself_refuses_an_overpayment_that_bypasses_the_service_layer():
    """Raw SQL, no lock, no service: the trigger keeps amount_paid and the CHECK rejects the row."""
    crew, fc, b = _book_crew(rate="33.34", heads="1", hours=(24, 48))
    client_for(crew.owner).post(f"/api/v1/equipment/bookings/{b['id']}/approve/")
    path = f"/api/v1/equipment/bookings/{b['id']}/payments/"
    assert _pay(fc, path, "33.33").status_code == 201
    booking = Booking.objects.get(pk=b["id"])
    payable_id, user_id = booking.payable_id, booking.requester_id
    _raw_insert_payment(payable_id, user_id, "0.01")  # exactly the remaining paisa: allowed
    assert Payable.objects.get(pk=payable_id).amount_paid == Decimal("33.34")
    with pytest.raises(IntegrityError):
        _raw_insert_payment(payable_id, user_id, "0.01")  # one paisa over
    assert Payment.objects.filter(payable_id=payable_id).count() == 2
    assert Payable.objects.get(pk=payable_id).amount_paid == Decimal("33.34")


@TXN
def test_the_trigger_keeps_amount_paid_equal_to_the_payment_rows_on_update_and_delete():
    crew, fc, b = _book_crew(rate="100.00", heads="1", hours=(24, 48))
    client_for(crew.owner).post(f"/api/v1/equipment/bookings/{b['id']}/approve/")
    path = f"/api/v1/equipment/bookings/{b['id']}/payments/"
    _pay(fc, path, "40.00")
    _pay(fc, path, "30.00")
    payable = Booking.objects.get(pk=b["id"]).payable
    assert payable.amount_paid == Decimal("70.00")
    row = payable.payments.get(amount=Decimal("30.00"))
    Payment.objects.filter(pk=row.pk).update(amount=Decimal("50.00"))
    payable.refresh_from_db()
    assert payable.amount_paid == Decimal("90.00")
    with pytest.raises(IntegrityError), transaction.atomic():  # raising a payment past the total
        Payment.objects.filter(pk=row.pk).update(amount=Decimal("70.00"))
    Payment.objects.filter(pk=row.pk).delete()
    payable.refresh_from_db()
    assert payable.amount_paid == Decimal("40.00")
    assert payable.amount_paid == sum(p.amount for p in payable.payments.all())


@TXN
def test_the_same_database_guard_covers_orders():
    oid, bc, _ = _confirmed_order(quantity="1", price="33.34")  # total 33.34
    for p in split_amount("33.34", 3):
        assert (
            bc.post(
                f"/api/v1/market/orders/{oid}/payments/",
                {"amount": str(p), "method": "cash"}, format="json",
            ).status_code == 201
        )  # fmt: skip
    order = Order.objects.get(pk=oid)
    assert order.payable.amount_paid == order.total_amount
    with pytest.raises(IntegrityError):
        _raw_insert_payment(order.payable_id, order.buyer_id, "0.01")
    over = bc.post(
        f"/api/v1/market/orders/{oid}/payments/",
        {"amount": "0.01", "method": "cash"},
        format="json",
    )
    assert over.status_code == 409 and over.json()["code"] == "payment_exceeds_total"


# ---- amount_paid is trigger-maintained: direct writes are refused by the database --------------


@TXN
def test_amount_paid_cannot_be_written_directly_by_sql_orm_or_a_stale_object():
    crew, fc, b = _book_crew(rate="100.00", heads="1", hours=(24, 48))
    client_for(crew.owner).post(f"/api/v1/equipment/bookings/{b['id']}/approve/")
    _pay(fc, f"/api/v1/equipment/bookings/{b['id']}/payments/", "40.00")
    payable = Booking.objects.get(pk=b["id"]).payable
    assert payable.amount_paid == Decimal("40.00")
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as c:
        c.execute("UPDATE core_payable SET amount_paid = 0 WHERE id = %s", [payable.pk])
    with pytest.raises(IntegrityError), transaction.atomic():
        Payable.objects.filter(pk=payable.pk).update(amount_paid=Decimal("1.00"))
    stale = Payable.objects.get(pk=payable.pk)
    _pay(
        fc, f"/api/v1/equipment/bookings/{b['id']}/payments/", "10.00"
    )  # now 50.00 in the database
    with pytest.raises(IntegrityError), transaction.atomic():
        stale.save()  # would write the old 40.00 back over 50.00
    with pytest.raises(IntegrityError), transaction.atomic():
        Payable.objects.create(kind="order", total_amount=Decimal("5.00"), amount_paid=Decimal("1"))
    payable.refresh_from_db()
    assert payable.amount_paid == Decimal("50.00")
    # the supported ways to change it still work: payments in, a total change that stays above paid
    Payable.objects.filter(pk=payable.pk).update(total_amount=Decimal("60.00"))
    payable.refresh_from_db()
    assert (payable.amount_paid, payable.total_amount) == (Decimal("50.00"), Decimal("60.00"))


# ---- acknowledging a booking payment: all three permission layers ------------------------------


def _paid_booking():
    """A confirmed crew booking with one declared instalment; returns what the tests need."""
    crew, fc, b = _book_crew(rate="100.00", heads="1", hours=(24, 48))
    owner = client_for(crew.owner)
    assert owner.post(f"/api/v1/equipment/bookings/{b['id']}/approve/").status_code == 200
    assert _pay(fc, f"/api/v1/equipment/bookings/{b['id']}/payments/", "40.00").status_code == 201
    body = fc.get(f"/api/v1/equipment/bookings/{b['id']}/").json()
    return crew, fc, owner, b["id"], body["payments"][0]["id"]


def _ack(client, booking_id, payment_id):
    return client.post(
        f"/api/v1/equipment/bookings/{booking_id}/acknowledge-payment/",
        {"payment": payment_id}, format="json",
    )  # fmt: skip


def _acknowledged(payment_id):
    return Payment.objects.get(pk=payment_id).acknowledged_at is not None


@TXN
def test_acknowledge_layer_1_role_on_the_route():
    from rest_framework.test import APIClient

    from .factories import UserFactory

    _, _, _, bid, pid = _paid_booking()
    assert _ack(APIClient(), bid, pid).status_code in (401, 403)  # not signed in
    # a signed-in user whose role is neither a requester nor a provider
    outsider = client_for(UserFactory(role_code="agri_buyer"))
    assert _ack(outsider, bid, pid).status_code == 403
    assert not _acknowledged(pid)


@TXN
def test_acknowledge_layer_2_object_ownership_in_get_queryset():
    _, _, _, bid, pid = _paid_booking()
    other_provider = client_for(make_crew("3").owner)  # a provider, but not this booking's
    other_farmer = client_for(FarmerProfileFactory().user)  # a farmer, but not this requester
    assert _ack(other_provider, bid, pid).status_code == 404  # the booking is invisible to them
    assert _ack(other_farmer, bid, pid).status_code == 404
    assert not _acknowledged(pid)


@TXN
def test_acknowledge_the_requester_who_can_see_the_booking_still_cannot_acknowledge_own_payment():
    _, fc, _, bid, pid = _paid_booking()
    r = _ack(fc, bid, pid)  # visible (they requested it) but not the provider
    assert r.status_code == 403, r.content
    assert not _acknowledged(pid)


@TXN
def test_acknowledge_cannot_reach_a_payment_on_another_booking_even_for_the_right_provider():
    crew, fc, owner, bid, _ = _paid_booking()
    # a second booking on the same provider's resource, with its own payment
    res = fc.post(
        "/api/v1/equipment/bookings/",
        {"resource": str(crew.pk), "starts_at": at(100).isoformat(),
         "ends_at": at(124).isoformat(), "quantity": "1"},
        format="json",
    )  # fmt: skip
    assert res.status_code == 201, res.content
    other = res.json()["id"]
    assert owner.post(f"/api/v1/equipment/bookings/{other}/approve/").status_code == 200
    assert _pay(fc, f"/api/v1/equipment/bookings/{other}/payments/", "5.00").status_code == 201
    other_pid = fc.get(f"/api/v1/equipment/bookings/{other}/").json()["payments"][0]["id"]
    r = _ack(owner, bid, other_pid)  # booking A's route, booking B's payment
    assert r.status_code == 400 and r.json()["code"] == "payment_not_found", r.content
    assert not _acknowledged(other_pid)
    junk = _ack(owner, bid, "00000000-0000-0000-0000-000000000000")
    assert junk.status_code == 400 and junk.json()["code"] == "payment_not_found"


@TXN
def test_acknowledge_by_the_right_provider_works_once_and_records_who():
    crew, _, owner, bid, pid = _paid_booking()
    assert _ack(owner, bid, pid).status_code == 200
    row = Payment.objects.get(pk=pid)
    assert row.acknowledged_by_id == crew.owner_id and row.acknowledged_at is not None
    first = row.acknowledged_at
    assert _ack(owner, bid, pid).status_code == 200  # repeating changes nothing
    assert Payment.objects.get(pk=pid).acknowledged_at == first
