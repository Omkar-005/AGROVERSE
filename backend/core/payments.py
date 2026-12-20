"""Instalment ledger shared by orders and bookings.

Parties and state rules (who pays, who acknowledges, when payment opens) belong to the owning
module, which authorises first and then calls these functions. This module owns the arithmetic and
the locking. The guarantee `amount_paid <= total_amount` does NOT rest on this code: it is a CHECK
constraint kept honest by a trigger on core_payment (see migration 0006), so a code path that
forgets the lock still cannot overpay."""

from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .models import Payable, Payment
from .money import money


class PaymentError(Exception):
    def __init__(self, message, code=None, **params):
        super().__init__(message)
        self.code = code
        self.params = params


class PaymentExceedsTotal(PaymentError):
    pass


def create_payable(kind: str, total) -> Payable:
    return Payable.objects.create(kind=kind, total_amount=money(total))


def sync_total(payable_id, total) -> None:
    """Keep the amount due in step with the order or booking it belongs to. If the new total is
    below what is already declared, the database refuses (CHECK payable_not_overpaid)."""
    Payable.objects.filter(pk=payable_id).update(total_amount=money(total))


def declare(payable_id, actor, amount, method, upi_reference="") -> Payment:
    amount = money(amount)
    if amount <= 0:
        raise PaymentError("Amount must be greater than zero.", code="amount_positive")
    if method == "upi" and not upi_reference.strip():
        raise PaymentError(
            "Enter the UPI reference for a UPI payment.", code="upi_reference_required"
        )
    with transaction.atomic():
        payable = Payable.objects.select_for_update().get(pk=payable_id)
        declared = payable.amount_paid
        if declared + amount > payable.total_amount:
            remaining = payable.total_amount - declared
            raise PaymentExceedsTotal(
                f"This would take the declared payments above the total. "
                f"Declared so far: {declared}; remaining: {remaining}.",
                code="payment_exceeds_total",
                declared=str(declared),
                remaining=str(remaining),
            )
        return Payment.objects.create(
            payable=payable, amount=amount, method=method,
            upi_reference=upi_reference.strip(), declared_by=actor,
        )  # fmt: skip


def record_advance(payable_id, actor, amount) -> tuple[Payment, bool]:
    """The one ledger entry for an order's advance, already acknowledged because the payee is the
    one recording it. Returns (payment, created). A second call returns the first entry and
    creates nothing; a unique partial index in PostgreSQL backs that up. Raises
    PaymentExceedsTotal if the other payments leave no room for it."""
    amount = money(amount)
    if amount <= 0:
        raise PaymentError("Amount must be greater than zero.", code="amount_positive")
    with transaction.atomic():
        payable = Payable.objects.select_for_update().get(pk=payable_id)
        existing = payable.payments.filter(is_advance=True).first()
        if existing:
            return existing, False
        declared = payable.amount_paid
        if declared + amount > payable.total_amount:
            remaining = payable.total_amount - declared
            raise PaymentExceedsTotal(
                f"The advance does not fit: declared {declared}, remaining {remaining}.",
                code="advance_exceeds_total",
                declared=str(declared),
                remaining=str(remaining),
            )
        now = timezone.now()
        return (
            Payment.objects.create(
                payable=payable, amount=amount, method="direct", is_advance=True,
                declared_by=actor, acknowledged_at=now, acknowledged_by=actor,
            ),
            True,
        )  # fmt: skip


def acknowledge(payment_id, actor) -> Payment:
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment_id)
        if payment.acknowledged_at:
            return payment  # already done; acknowledging twice changes nothing
        payment.acknowledged_at = timezone.now()
        payment.acknowledged_by = actor
        payment.save(update_fields=["acknowledged_at", "acknowledged_by", "updated_at"])
        return payment


def declared_total(payable: Payable | None) -> Decimal:
    return payable.amount_paid if payable else Decimal("0.00")


def acknowledged_total(payable: Payable | None) -> Decimal:
    if not payable:
        return Decimal("0.00")
    rows = payable.payments.filter(acknowledged_at__isnull=False).values_list("amount", flat=True)
    return sum(rows, Decimal("0.00"))


def status(payable: Payable | None, total) -> str:
    paid = acknowledged_total(payable)
    if paid <= 0:
        return "unpaid"
    return "paid" if paid >= total else "partial"
