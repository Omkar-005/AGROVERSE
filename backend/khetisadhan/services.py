"""khetisadhan business rules. Cross-module reads from other modules go through this file.

Concurrency: every decision on a resource takes `SELECT ... FOR UPDATE` on its row first,
so approvals for one resource are serialised. The EXCLUDE constraint on Booking is the backstop
that makes a wrong answer impossible even if this lock were bypassed.
"""

from datetime import UTC
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from coordination.outbox import emit

from .models import AvailabilityWindow, Booking, Resource, ResourceCategory


class _Error(Exception):
    """`code` and `params` let the UI translate; str(exc) is the English fallback."""

    def __init__(self, message, code=None, **params):
        super().__init__(message)
        self.code = code
        self.params = params


class BookingConflict(_Error):
    """Valid request, conflicting state (HTTP 409)."""


class BookingRuleError(_Error):
    """Breaks a business rule (HTTP 400)."""


class BookingForbidden(_Error):
    """Caller may not do this (HTTP 403)."""


def iso(dt) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _window_text(start, end) -> str:
    s, e = start.astimezone(UTC), end.astimezone(UTC)
    return f"{s:%Y-%m-%d %H:%M} to {e:%Y-%m-%d %H:%M} UTC"


def _conflict(resource, other: Booking) -> BookingConflict:
    return BookingConflict(
        f"{resource.name} is already booked from {_window_text(other.starts_at, other.ends_at)}.",
        code="booking_conflict",
        resource=resource.name,
        starts_at=iso(other.starts_at),
        ends_at=iso(other.ends_at),
    )


def _overlapping_confirmed(resource, start, end, exclude_pk=None):
    qs = Booking.objects.filter(
        resource=resource, status=Booking.CONFIRMED, starts_at__lt=end, ends_at__gt=start
    )
    return qs.exclude(pk=exclude_pk) if exclude_pk else qs


def is_storage(resource: Resource) -> bool:
    return resource.category.kind == ResourceCategory.STORAGE


def price_for(resource: Resource, start, end):
    """Machinery only: rate x duration. Storage is quoted by the provider, not computed here."""
    if is_storage(resource):
        return None
    per = Decimal(3600 if resource.rate_unit == Resource.HOUR else 86400)
    amount = resource.rate * Decimal((end - start).total_seconds()) / per
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ---- availability ----------------------------------------------------------------------------


def add_window(resource_id, actor, start, end) -> AvailabilityWindow:
    resource = Resource.objects.get(pk=resource_id)
    if resource.owner_id != actor.id:
        raise BookingForbidden("Only the owner sets availability.")
    if end <= start:
        raise BookingRuleError("The window must end after it starts.", code="end_after_start")
    return AvailabilityWindow.objects.create(resource=resource, starts_at=start, ends_at=end)


def _inside_availability(resource, start, end) -> bool:
    windows = list(resource.windows.all())
    return not windows or any(w.starts_at <= start and end <= w.ends_at for w in windows)


# ---- booking flow ----------------------------------------------------------------------------


def request_booking(requester, resource_id, start, end, quantity=None, note="") -> Booking:
    resource = Resource.objects.select_related("category", "capacity_unit").get(pk=resource_id)
    if not resource.is_active:
        raise BookingRuleError("This resource is not available.", code="resource_inactive")
    if resource.owner_id == requester.id:
        raise BookingRuleError("You cannot book your own resource.", code="own_resource")
    if end <= start:
        raise BookingRuleError("The booking must end after it starts.", code="end_after_start")
    if end <= timezone.now():
        raise BookingRuleError("The booking is in the past.", code="in_the_past")
    if not _inside_availability(resource, start, end):
        raise BookingRuleError(
            "This resource is not available in that period.", code="outside_availability"
        )
    storage = is_storage(resource)
    if storage:
        if quantity is None or quantity <= 0:
            raise BookingRuleError("Enter how much you want to store.", code="quantity_required")
        if quantity > resource.capacity_quantity:
            raise BookingRuleError(
                "That is more than the whole capacity.",
                code="storage_capacity_exceeded",
                free=str(resource.capacity_quantity.quantize(Decimal("0.001"))),
            )
    else:
        quantity = None
        clash = _overlapping_confirmed(resource, start, end).first()
        if clash:  # refuse early; approval re-checks under the lock
            raise _conflict(resource, clash)
    return Booking.objects.create(
        resource=resource, requester=requester, starts_at=start, ends_at=end,
        quantity=quantity, exclusive=not storage, note=note,
        total_price=price_for(resource, start, end),
    )  # fmt: skip


def _peak_usage(resource, start, end, exclude_pk) -> Decimal:
    """Highest simultaneous confirmed quantity at any instant inside [start, end)."""
    rows = list(_overlapping_confirmed(resource, start, end, exclude_pk))
    points = {start} | {b.starts_at for b in rows if start <= b.starts_at < end}
    peak = Decimal("0")
    for p in points:
        peak = max(
            peak, sum((b.quantity or Decimal("0")) for b in rows if b.starts_at <= p < b.ends_at)
        )
    return peak


def approve_booking(booking_id, actor) -> Booking:
    with transaction.atomic():
        pk = Booking.objects.values_list("resource_id", flat=True).get(pk=booking_id)
        resource = (  # the lock that serialises decisions on this resource
            Resource.objects.select_for_update().select_related("category").get(pk=pk)
        )
        booking = Booking.objects.select_for_update().get(pk=booking_id)
        if resource.owner_id != actor.id:
            raise BookingForbidden("Only the provider decides on a booking.")
        if booking.status != Booking.REQUESTED:
            raise BookingConflict(
                f"A booking that is {booking.status} cannot be approved.",
                code="booking_not_pending",
            )
        if booking.exclusive:
            clash = _overlapping_confirmed(
                resource, booking.starts_at, booking.ends_at, booking.pk
            ).first()
            if clash:
                raise _conflict(resource, clash)
        else:
            free = resource.capacity_quantity - _peak_usage(
                resource, booking.starts_at, booking.ends_at, booking.pk
            )
            if booking.quantity > free:
                free = max(free, Decimal("0"))
                raise BookingConflict(
                    f"{resource.name} holds {resource.capacity_quantity:.3f} at most; only "
                    f"{free:.3f} is free from {_window_text(booking.starts_at, booking.ends_at)}.",
                    code="storage_capacity_exceeded",
                    resource=resource.name,
                    capacity=str(resource.capacity_quantity.quantize(Decimal("0.001"))),
                    free=str(free.quantize(Decimal("0.001"))),
                    starts_at=iso(booking.starts_at),
                    ends_at=iso(booking.ends_at),
                )
        booking.status = Booking.CONFIRMED
        booking.decided_at = timezone.now()
        try:
            with transaction.atomic():
                booking.save(update_fields=["status", "decided_at", "updated_at"])
        except IntegrityError as exc:  # the EXCLUDE constraint: never expected past the lock
            clash = _overlapping_confirmed(
                resource, booking.starts_at, booking.ends_at, booking.pk
            ).first()
            raise (
                _conflict(resource, clash)
                if clash
                else BookingConflict("Booking conflict.", code="booking_conflict")
            ) from exc
        emit(
            "booking.confirmed", "khetisadhan",
            {"booking_id": str(booking.pk), "resource_id": str(resource.pk),
             "starts_at": iso(booking.starts_at), "ends_at": iso(booking.ends_at)},
            aggregate_type="booking", aggregate_id=booking.pk,
        )  # fmt: skip
    return booking


def reject_booking(booking_id, actor, note="") -> Booking:
    with transaction.atomic():
        booking = (
            Booking.objects.select_for_update(of=("self",))
            .select_related("resource")
            .get(pk=booking_id)
        )
        if booking.resource.owner_id != actor.id:
            raise BookingForbidden("Only the provider decides on a booking.")
        if booking.status != Booking.REQUESTED:
            raise BookingConflict(
                f"A booking that is {booking.status} cannot be rejected.",
                code="booking_not_pending",
            )
        booking.status, booking.decided_at, booking.decision_note = (
            Booking.REJECTED,
            timezone.now(),
            note,
        )
        booking.save(update_fields=["status", "decided_at", "decision_note", "updated_at"])
    return booking


def cancel_booking(booking_id, actor) -> Booking:
    with transaction.atomic():
        booking = (
            Booking.objects.select_for_update(of=("self",))
            .select_related("resource")
            .get(pk=booking_id)
        )
        if actor.id not in (booking.requester_id, booking.resource.owner_id):
            raise BookingForbidden("You are not a party to this booking.")
        if booking.status not in (Booking.REQUESTED, Booking.CONFIRMED):
            raise BookingConflict(
                f"A booking that is {booking.status} cannot be cancelled.",
                code="booking_not_cancellable",
            )
        was_confirmed = booking.status == Booking.CONFIRMED
        booking.status, booking.decided_at = Booking.CANCELLED, timezone.now()
        booking.save(update_fields=["status", "decided_at", "updated_at"])
        if was_confirmed:
            emit(
                "booking.cancelled", "khetisadhan",
                {"booking_id": str(booking.pk), "resource_id": str(booking.resource_id)},
                aggregate_type="booking", aggregate_id=booking.pk,
            )  # fmt: skip
    return booking


def complete_booking(booking_id, actor) -> Booking:
    with transaction.atomic():
        booking = (
            Booking.objects.select_for_update(of=("self",))
            .select_related("resource")
            .get(pk=booking_id)
        )
        if booking.resource.owner_id != actor.id:
            raise BookingForbidden("Only the provider completes a booking.")
        if booking.status != Booking.CONFIRMED:
            raise BookingConflict(
                f"A booking that is {booking.status} cannot be completed.",
                code="booking_not_confirmed",
            )
        booking.status = Booking.COMPLETED
        booking.save(update_fields=["status", "updated_at"])
    return booking


def transitions_for(booking: Booking, user) -> list[str]:
    """Actions this user may take now; the UI renders exactly these."""
    owner = booking.resource.owner_id == user.id
    mine = booking.requester_id == user.id
    out = []
    if booking.status == Booking.REQUESTED and owner:
        out += ["approve", "reject"]
    if booking.status == Booking.CONFIRMED and owner:
        out.append("complete")
    if booking.status in (Booking.REQUESTED, Booking.CONFIRMED) and (owner or mine):
        out.append("cancel")
    return out


# ---- cross-module reads (used by fasalmitra in Phase 4) ----------------------------------------


def is_resource_free(resource_id, start, end) -> bool:
    resource = Resource.objects.select_related("category").get(pk=resource_id)
    if is_storage(resource):
        return True
    return not _overlapping_confirmed(resource, start, end).exists()
