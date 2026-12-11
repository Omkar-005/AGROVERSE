"""Money: NUMERIC(12,2) everywhere, rounded once where first stored, compared exactly, and a total
that is split into parts always sums back to itself (the last part takes the remainder paisa)."""

from decimal import Decimal

import pytest
from django.apps import apps
from django.db import connection
from django.db.models import DecimalField

from core.money import money, split_amount
from kisanmandi import services as market
from kisanmandi.models import Order

from .conftest import client_for
from .factories import FarmerProfileFactory
from .test_khetisadhan import TXN, at, make_crew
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


@TXN
def test_a_crew_total_that_does_not_divide_evenly_is_stored_rounded_and_pays_off_exactly():
    # 100.00 per head-day x 11 heads x 1 hour = 45.8333... -> stored once as 45.83
    crew = make_crew("15")
    crew.rate = Decimal("100.00")
    crew.save()
    fc = client_for(FarmerProfileFactory().user)
    res = fc.post(
        "/api/v1/equipment/bookings/",
        {"resource": str(crew.pk), "starts_at": at(24).isoformat(),
         "ends_at": at(25).isoformat(), "quantity": "11"},
        format="json",
    )  # fmt: skip
    assert res.status_code == 201, res.content
    total = Decimal(res.json()["total_price"])
    assert str(total) == "45.83"  # the stored, rounded amount is what is returned and charged

    # Bookings have no payment ledger yet, only orders do: pay the crew total as an order's total
    # in three instalments, which is the rule the future booking ledger must keep.
    oid, bc, _ = _confirmed_order(quantity="1", price="1.00")
    Order.objects.filter(pk=oid).update(total_amount=total)
    parts = split_amount(total, 3)
    assert [str(p) for p in parts] == ["15.27", "15.27", "15.29"]

    def pay(amount):
        return bc.post(
            f"/api/v1/market/orders/{oid}/payments/",
            {"amount": str(amount), "method": "cash"},
            format="json",
        )

    for p in parts:
        assert pay(p).status_code == 201
    order = Order.objects.get(pk=oid)
    assert market.declared_total(order) == order.total_amount  # exact equality, no epsilon
    body = bc.get(f"/api/v1/market/orders/{oid}/").json()
    assert (body["amount_declared"], body["amount_remaining"]) == ("45.83", "0.00")

    over = pay("0.01")
    assert over.status_code == 409, over.content
    assert over.json()["code"] == "payment_exceeds_total"
    assert market.declared_total(Order.objects.get(pk=oid)) == total  # nothing was added
