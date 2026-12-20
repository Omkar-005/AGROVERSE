"""The advance and the payment ledger are one thing: marking the advance received writes exactly
one ledger entry, in the same transaction, and "Record a payment" counts it.

Presence before absence: every "nothing was created" check first proves that the one entry is there.
"""

from decimal import Decimal

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone

from core.models import Payable, Payment
from kisanmandi.models import Order

from .conftest import client_for
from .test_advance_and_phone import ORDERS, confirm, placed

pytestmark = pytest.mark.django_db


def confirmed(pct=20):
    """4 x 1900 = 7600; 20% advance = 1520."""
    listing, bc, fc, oid = placed()
    assert confirm(fc, oid, pct).status_code == 200
    return bc, fc, oid


def advance_entries(oid):
    return list(Payment.objects.filter(payable__order=oid, is_advance=True))


def pay(bc, oid, amount, key=None):
    extra = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
    return bc.post(
        f"{ORDERS}{oid}/payments/",
        {"amount": str(amount), "method": "cash"},
        format="json",
        **extra,
    )


def mark(fc, oid, key=None):
    extra = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
    return fc.post(f"{ORDERS}{oid}/advance-received/", **extra)


def test_marking_the_advance_writes_exactly_one_acknowledged_ledger_entry():
    bc, fc, oid = confirmed()
    assert advance_entries(oid) == []  # nothing yet
    r = mark(fc, oid)
    assert r.status_code == 200, r.content
    entries = advance_entries(oid)
    assert len(entries) == 1  # present first
    e = entries[0]
    assert isinstance(e.amount, Decimal) and e.amount == Decimal("1520.00")
    assert e.method == "direct" and e.acknowledged_at is not None
    body = r.json()
    assert body["amount_declared"] == "1520.00" and body["amount_remaining"] == "6080.00"
    assert body["payment_status"] == "partial"
    assert [p["is_advance"] for p in body["payments"]] == [True]
    assert Payable.objects.get(order=oid).amount_paid == Decimal("1520.00")


def test_a_retry_with_the_same_key_or_a_second_press_creates_no_second_entry():
    bc, fc, oid = confirmed()
    first = mark(fc, oid, key="adv-1")
    assert first.status_code == 200 and len(advance_entries(oid)) == 1
    replay = mark(fc, oid, key="adv-1")
    assert replay.status_code == 200 and replay.headers.get("Idempotent-Replay") == "true"
    again = mark(fc, oid)  # no key: a second press
    assert again.status_code == 409 and again.json()["code"] == "advance_already_received"
    assert len(advance_entries(oid)) == 1
    assert Payment.objects.filter(payable__order=oid).count() == 1


def test_remaining_is_total_minus_advance_minus_other_payments():
    bc, fc, oid = confirmed()
    assert mark(fc, oid).status_code == 200
    assert pay(bc, oid, "1000.00").status_code == 201
    r = bc.get(f"{ORDERS}{oid}/").json()
    assert r["total_amount"] == "7600.00" and r["amount_declared"] == "2520.00"
    assert r["amount_remaining"] == "5080.00"  # 7600 - 1520 - 1000


def test_over_payment_is_refused_with_the_advance_counted():
    bc, fc, oid = confirmed()
    assert mark(fc, oid).status_code == 200
    assert pay(bc, oid, "6080.00").status_code == 201  # exactly what is left: allowed
    assert bc.get(f"{ORDERS}{oid}/").json()["amount_remaining"] == "0.00"
    over = pay(bc, oid, "0.01")
    assert over.status_code == 409 and over.json()["code"] == "payment_exceeds_total"
    assert Payable.objects.get(order=oid).amount_paid == Decimal("7600.00")


def test_over_payment_is_refused_when_it_only_exceeds_because_of_the_advance():
    bc, fc, oid = confirmed()
    assert mark(fc, oid).status_code == 200
    over = pay(bc, oid, "6080.01")  # fits the total on its own, not after the advance
    assert over.status_code == 409 and over.json()["code"] == "payment_exceeds_total"
    assert over.json()["params"]["remaining"] == "6080.00"


def test_an_advance_not_marked_received_does_not_reduce_the_remaining_amount():
    bc, fc, oid = confirmed()
    r = bc.get(f"{ORDERS}{oid}/").json()
    assert r["advance_amount"] == "1520.00" and r["status"] == "confirmed"  # present first
    assert r["advance_received_at"] is None and r["payments"] == []
    assert r["amount_remaining"] == "7600.00" and r["amount_declared"] == "0.00"
    assert advance_entries(oid) == []


def test_marking_the_advance_is_refused_if_other_payments_leave_no_room_and_nothing_is_kept():
    bc, fc, oid = confirmed()
    assert pay(bc, oid, "7600.00").status_code == 201  # buyer already recorded the whole total
    r = mark(fc, oid)
    assert r.status_code == 409 and r.json()["code"] == "advance_exceeds_total"
    order = Order.objects.get(pk=oid)
    assert order.advance_received_at is None  # the mark rolled back with the entry
    assert advance_entries(oid) == []


def test_the_database_allows_only_one_advance_entry_per_order():
    bc, fc, oid = confirmed()
    assert mark(fc, oid).status_code == 200
    payable = Payable.objects.get(order=oid)
    first = advance_entries(oid)[0]
    with pytest.raises(IntegrityError), transaction.atomic():
        Payment.objects.create(
            payable=payable, amount=Decimal("1.00"), method="direct", is_advance=True,
            declared_by=first.declared_by,
        )  # fmt: skip


def test_a_client_cannot_declare_a_payment_as_paid_directly():
    bc, fc, oid = confirmed()
    r = bc.post(f"{ORDERS}{oid}/payments/", {"amount": "10.00", "method": "direct"}, format="json")
    assert r.status_code == 400
    assert Payment.objects.filter(payable__order=oid).count() == 0


def test_backfill_adds_the_missing_entry_once_and_is_safe_to_repeat(capsys):
    bc, fc, oid = confirmed()
    # an order marked received before the ledger link existed: stamp set, no entry
    Order.objects.filter(pk=oid).update(advance_received_at=timezone.now())
    assert advance_entries(oid) == []
    call_command("backfill_advance_payments")
    assert "added 1, already had it 0, skipped 0" in capsys.readouterr().out
    entries = advance_entries(oid)
    assert len(entries) == 1 and entries[0].amount == Decimal("1520.00")
    call_command("backfill_advance_payments")
    assert "added 0, already had it 1, skipped 0" in capsys.readouterr().out
    assert len(advance_entries(oid)) == 1
    assert (
        client_for(bc.handler._force_user).get(f"{ORDERS}{oid}/").json()["amount_remaining"]
        == "6080.00"
    )


def test_backfill_skips_an_order_with_no_room_instead_of_forcing_it(capsys):
    bc, fc, oid = confirmed()
    assert pay(bc, oid, "7600.00").status_code == 201
    Order.objects.filter(pk=oid).update(advance_received_at=timezone.now())
    call_command("backfill_advance_payments")
    out = capsys.readouterr()
    assert "added 0, already had it 0, skipped 1" in out.out and "skipped" in out.err
    assert advance_entries(oid) == []
