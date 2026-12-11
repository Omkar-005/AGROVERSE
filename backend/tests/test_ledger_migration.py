"""The data migration that moved order payments onto the shared ledger (kisanmandi 0003).

A copy migration that silently drops or duplicates rows only shows up once real money is in it, so
this test builds the OLD schema, puts payment rows in it, runs the real migrations forward, and
checks that every row landed with the same amount, order and flags, and that `amount_paid` was
recomputed to the same value."""

from decimal import Decimal

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from core.models import Payable, Payment
from kisanmandi.models import Order

from .test_kisanmandi import TXN, _confirmed_order

OLD = [
    ("core", "0004_unit_head"),
    ("kisanmandi", "0002_seed_crops"),
    ("khetisadhan", "0006_seed_transport_category"),
]


def _executor():
    return MigrationExecutor(connection)


def _latest():
    ex = _executor()
    return ex.loader.graph.leaf_nodes()


@TXN
def test_the_copy_migration_moves_every_payment_row_and_recomputes_amount_paid():
    # Orders are made on the current schema; stepping back to the old one drops the ledger tables
    # and the payable column but keeps the orders.
    o1, _, _ = _confirmed_order(quantity="5", price="20.00")  # total 100.00, three payments
    o2, _, _ = _confirmed_order(quantity="3", price="10.01")  # total 30.03, one payment
    o3, _, _ = _confirmed_order(quantity="1", price="7.00")  # no payments at all
    totals = {str(o.pk): o.total_amount for o in Order.objects.all()}
    assert totals[o1] == Decimal("100.00")

    ex = _executor()
    ex.migrate(OLD)
    try:
        old = _executor().loader.project_state(OLD).apps
        Rec = old.get_model("kisanmandi", "PaymentRecord")
        User = old.get_model("core", "User")
        who = User.objects.first()
        stamp = timezone.now()
        spec = [
            (o1, "33.33", "upi", "UTR0001", True),
            (o1, "33.33", "cash", "", False),
            (o1, "33.34", "bank", "", True),
            (o2, "30.03", "cash", "", False),
        ]
        legacy = []
        for oid, amount, method, ref, ack in spec:
            r = Rec.objects.create(
                order_id=oid, amount=Decimal(amount), method=method, upi_reference=ref,
                declared_by=who, acknowledged_at=stamp if ack else None,
                acknowledged_by=who if ack else None,
            )  # fmt: skip
            legacy.append((str(r.pk), oid, Decimal(amount), method, ref, ack, r.created_at))
        assert Rec.objects.count() == 4
    finally:
        _executor().migrate(_latest())

    rows = {str(p.pk): p for p in Payment.objects.select_related("payable__order")}
    assert len(rows) == len(legacy) == 4  # none dropped, none duplicated
    assert Payment.objects.count() == 4
    for pk, oid, amount, method, ref, ack, created in legacy:
        p = rows[pk]  # same id
        assert str(p.payable.order.pk) == oid  # same order
        assert (p.amount, p.method, p.upi_reference) == (amount, method, ref)  # exact amounts
        assert (p.acknowledged_at is not None) is ack
        assert p.created_at == created  # history keeps its timestamps
    # amount_paid is recomputed (by the trigger) to the same value as the old rows summed to
    for oid, expected in ((o1, Decimal("100.00")), (o2, Decimal("30.03"))):
        payable = Order.objects.get(pk=oid).payable
        assert payable.total_amount == totals[oid]
        assert payable.amount_paid == expected
        assert payable.payments.count() == sum(1 for s in spec if s[0] == oid)
    assert Order.objects.get(pk=o3).payable is None  # an order with no payments gets no ledger
    assert Payable.objects.count() == 2
    assert sum(p.amount for p in Payment.objects.all()) == sum(Decimal(s[1]) for s in spec)
