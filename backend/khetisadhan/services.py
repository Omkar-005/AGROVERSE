"""khetisadhan business rules. Cross-module reads from other modules go through this file.

Concurrency: every decision on a resource takes `SELECT ... FOR UPDATE` on its row first,
so approvals for one resource are serialised. The EXCLUDE constraint on Booking is the backstop
that makes a wrong answer impossible even if this lock were bypassed.
"""

from datetime import UTC
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from coordination.geo import within_km
from coordination.outbox import emit
from core.money import money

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


def uses_capacity(resource: Resource) -> bool:
    """Storage rooms and labour crews share the same rule: many bookings at once, each asking for
    part of a fixed capacity (tonnes, heads), never more than the capacity in total."""
    return resource.category.kind in (ResourceCategory.STORAGE, ResourceCategory.LABOUR)


def price_for(resource: Resource, start, end, quantity=None):
    """Machinery: rate x duration. Crews: rate x heads x days. Storage is quoted by the provider."""
    if is_storage(resource):
        return None
    seconds = Decimal((end - start).total_seconds())
    if resource.rate_unit == Resource.HEAD_DAY:
        amount = resource.rate * (quantity or Decimal("0")) * seconds / Decimal(86400)
    else:
        per = Decimal(3600 if resource.rate_unit == Resource.HOUR else 86400)
        amount = resource.rate * seconds / per
    return money(amount)  # the one place this amount is rounded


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
    shared = uses_capacity(resource)
    if shared:
        if quantity is None or quantity <= 0:
            raise BookingRuleError("Enter how much you need.", code="quantity_required")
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
        quantity=quantity, exclusive=not shared, note=note,
        total_price=price_for(resource, start, end, quantity),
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
        booking.needs_reconfirmation, booking.reconfirmation_reason = (
            False,
            "",
        )  # an explicit decision
        try:
            with transaction.atomic():
                booking.save(
                    update_fields=[
                        "status",
                        "decided_at",
                        "needs_reconfirmation",
                        "reconfirmation_reason",
                        "updated_at",
                    ]
                )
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
        if booking.needs_reconfirmation:
            raise BookingConflict(
                "Reconfirm this booking first: what it was booked for has changed.",
                code="booking_needs_reconfirmation",
            )
        booking.status = Booking.COMPLETED
        booking.save(update_fields=["status", "updated_at"])
    return booking


def transitions_for(booking: Booking, user) -> list[str]:
    """Actions this user may take now; the UI renders exactly these."""
    owner = booking.resource.owner_id == user.id
    mine = booking.requester_id == user.id
    out = []
    if (
        booking.needs_reconfirmation
        and owner
        and booking.status in (Booking.REQUESTED, Booking.CONFIRMED)
    ):
        out.append("reconfirm")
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
    if uses_capacity(resource):
        return True
    return not _overlapping_confirmed(resource, start, end).exists()


def reconfirm_booking(booking_id, actor) -> Booking:
    """The provider confirms they can still serve a booking that another module flagged."""
    with transaction.atomic():
        booking = (
            Booking.objects.select_for_update(of=("self",))
            .select_related("resource")
            .get(pk=booking_id)
        )
        if booking.resource.owner_id != actor.id:
            raise BookingForbidden("Only the provider reconfirms a booking.")
        live = booking.status in (Booking.REQUESTED, Booking.CONFIRMED)
        if not booking.needs_reconfirmation or not live:
            raise BookingConflict(
                "This booking is not waiting for reconfirmation.", code="booking_not_flagged"
            )
        booking.needs_reconfirmation, booking.reconfirmation_reason = False, ""
        booking.save(update_fields=["needs_reconfirmation", "reconfirmation_reason", "updated_at"])
        emit(
            "booking.reconfirmed", "khetisadhan",
            {"booking_id": str(booking.pk)}, aggregate_type="booking", aggregate_id=booking.pk,
        )  # fmt: skip
    return booking


# ---- cross-module API (fasalmitra calls these; it never imports this module's models) ------------


def summarise(booking: Booking) -> dict:
    return {
        "booking_id": str(booking.pk),
        "resource_name": booking.resource.name,
        "category": booking.resource.category.code,
        "kind": booking.resource.category.kind,
        "quantity": str(booking.quantity) if booking.quantity is not None else None,
        "status": booking.status,
        "starts_at": iso(booking.starts_at),
        "ends_at": iso(booking.ends_at),
        "needs_reconfirmation": booking.needs_reconfirmation,
        "reconfirmation_reason": booking.reconfirmation_reason,
    }


def booking_summary_for_requester(booking_id, user) -> dict:
    """A booking the user requested, or an error (to attach it to something in another module)."""
    try:
        booking = Booking.objects.select_related("resource__category").get(pk=booking_id)
    except (Booking.DoesNotExist, ValueError, TypeError, ValidationError) as exc:
        raise BookingRuleError("No such booking.", code="booking_not_found") from exc
    if booking.requester_id != user.id:
        raise BookingForbidden("That is not your booking.", code="not_your_booking")
    return summarise(booking)


def booking_summaries(booking_ids) -> dict[str, dict]:
    rows = Booking.objects.select_related("resource__category").filter(pk__in=list(booking_ids))
    return {str(b.pk): summarise(b) for b in rows}


def flag_for_reconfirmation(booking_ids, requester, reason_code: str) -> list[dict]:
    """Mark the requester's live (requested or confirmed) bookings as needing reconfirmation.

    Times and status are left exactly as they are: nothing is rescheduled. Returns a summary of each
    live booking now flagged; events go out only for the ones newly flagged. Cancelled, rejected and
    completed bookings are ignored."""
    flagged = []
    with transaction.atomic():
        rows = (
            Booking.objects.select_for_update(of=("self",))
            .select_related("resource__category")
            .filter(
                pk__in=list(booking_ids), requester=requester,
                status__in=(Booking.REQUESTED, Booking.CONFIRMED),
            )
        )  # fmt: skip
        for booking in rows:
            if not booking.needs_reconfirmation:
                booking.needs_reconfirmation, booking.reconfirmation_reason = True, reason_code
                booking.save(
                    update_fields=["needs_reconfirmation", "reconfirmation_reason", "updated_at"]
                )
                emit(
                    "booking.needs_reconfirmation", "khetisadhan",
                    {"booking_id": str(booking.pk), "reason": reason_code},
                    aggregate_type="booking", aggregate_id=booking.pk,
                )  # fmt: skip
            flagged.append(summarise(booking))
    return flagged


def _postgis_available() -> bool:
    with connection.cursor() as cur:
        cur.execute("SELECT to_regclass('spatial_ref_sys') IS NOT NULL")
        return cur.fetchone()[0]


def available_machinery(
    category_codes, start, end, near=None, radius_km=100, limit=5
) -> list[dict]:
    """Active machinery of the given categories with no confirmed booking in [start, end).
    Nearest first when `near` (a Point) is given and PostGIS is present; otherwise by name."""
    qs = Resource.objects.select_related("category").filter(
        is_active=True,
        category__code__in=list(category_codes),
        category__kind=ResourceCategory.MACHINERY,
    )
    taken = Booking.objects.filter(
        status=Booking.CONFIRMED, exclusive=True, starts_at__lt=end, ends_at__gt=start
    ).values("resource_id")
    qs = qs.exclude(pk__in=taken)
    if near is not None and _postgis_available():
        qs = within_km(qs, "location", near, radius_km)
    else:
        qs = qs.order_by("name")
    out = []
    for r in qs[:limit]:
        d = getattr(r, "distance_m", None)
        out.append(
            {
                "resource_id": str(r.pk), "name": r.name, "category": r.category.code,
                "distance_km": None if d is None else round(d.m / 1000, 1),
            }
        )  # fmt: skip
    return out
