"""fasalmitra business rules. Reads other modules only through their `services`."""

from datetime import UTC, date, datetime, time, timedelta

from django.contrib.gis.geos import Point
from django.db import transaction
from django.db.models import Sum

from coordination.outbox import emit
from core import access
from core.models import Farm, Unit
from khetisadhan import services as equipment
from kisanmandi import services as market

from .models import (
    AttendanceRecord,
    CropPlan,
    HarvestDateChange,
    HarvestOperation,
    HarvestOperationFarm,
    PlanBooking,
    SaleCommitment,
)

REASON = "harvest_date_changed"
HARVEST_MACHINERY = ["harvester", "thresher"]


class PlanError(Exception):
    def __init__(self, message, code=None, **params):
        super().__init__(message)
        self.code = code
        self.params = params


class PlanConflict(PlanError):
    """HTTP 409."""


class PlanRuleError(PlanError):
    """HTTP 400."""


def attach_booking(plan: CropPlan, user, booking_id, purpose="") -> PlanBooking:
    summary = equipment.booking_summary_for_requester(booking_id, user)  # raises if not theirs
    if summary["kind"] == "storage":
        raise PlanRuleError("Storage does not depend on a harvest date.", code="not_harvest_work")
    if PlanBooking.objects.filter(booking_id=booking_id).exists():
        raise PlanConflict("That booking is already attached to a plan.", code="booking_attached")
    return PlanBooking.objects.create(plan=plan, booking_id=booking_id, purpose=purpose)


def change_harvest_date(plan_id, actor, new_date, reason="") -> tuple[CropPlan, list[dict]]:
    """Move the harvest date and flag every dependent booking for re-confirmation.

    Nothing is rescheduled: khetisadhan keeps each booking's times and status and marks it; the
    provider reconfirms or either side cancels."""
    with transaction.atomic():
        plan = CropPlan.objects.select_for_update().get(pk=plan_id)
        if plan.farmer.user_id != actor.id:
            raise PlanRuleError("Only the farmer who owns this plan changes its dates.")
        old = plan.harvest_date
        if old == new_date:
            return plan, []
        plan.harvest_date = new_date
        plan.save(update_fields=["harvest_date", "updated_at"])
        ids = list(plan.plan_bookings.values_list("booking_id", flat=True))
        flagged = equipment.flag_for_reconfirmation(ids, actor, REASON) if ids else []
        HarvestDateChange.objects.create(
            plan=plan, old_date=old, new_date=new_date, reason=reason, changed_by=actor,
            flagged_count=len(flagged),
        )  # fmt: skip
        emit(
            "harvest.date_changed", "fasalmitra",
            {"plan_id": str(plan.pk), "old": old.isoformat() if old else None,
             "new": new_date.isoformat(), "flagged": len(flagged)},
            aggregate_type="CropPlan", aggregate_id=plan.pk,
        )  # fmt: skip
    return plan, flagged


def refresh_suggestions(plan: CropPlan) -> None:
    """Free harvest machinery near the farm in the days around the harvest date (khetisadhan)."""
    if plan.harvest_date is None:
        plan.suggested_machinery = []
    else:
        start = datetime.combine(plan.harvest_date, time(0), UTC)
        near = plan.farm.location if plan.farm_id else None
        plan.suggested_machinery = equipment.available_machinery(
            HARVEST_MACHINERY,
            start,
            start + timedelta(days=1),
            near=near if isinstance(near, Point) else None,
        )
    plan.save(update_fields=["suggested_machinery", "updated_at"])


def record_confirmed_order(order_id) -> int:
    """order.confirmed: note the commitment on the farmer's plan (creating one if none exists).
    Idempotent: replaying an order changes nothing. Returns the number of plans touched."""
    touched = 0
    for row in market.order_supply(order_id):
        farm = Farm.objects.filter(pk=row["farm_id"]).first() if row["farm_id"] else None
        plan = (
            CropPlan.objects.filter(
                farmer_id=row["farmer_id"], crop_code=row["crop_code"], status=CropPlan.ACTIVE
            )
            .order_by("-created_at")
            .first()
        )
        created = plan is None
        if created:
            plan = CropPlan.objects.create(
                farmer_id=row["farmer_id"], farm=farm, crop_code=row["crop_code"],
                harvest_date=row["harvest_date"], source=CropPlan.ORDER,
                name=row["crop_code"],
            )  # fmt: skip
        SaleCommitment.objects.update_or_create(
            plan=plan, order_id=order_id,
            defaults={"quantity": row["quantity"], "unit": Unit.objects.get(code=row["unit_code"])},
        )  # fmt: skip
        if created or not plan.suggested_machinery:
            refresh_suggestions(plan)
        touched += 1
    return touched


# ---- attendance --------------------------------------------------------------------------------


def plan_for_recorder(plan_id, user):
    """The plan if this user may record attendance (owner, or FPO with live manage consent)."""
    qs = CropPlan.objects.filter(pk=plan_id)
    if user.role_code == "fpo":
        qs = qs.filter(farmer_id__in=access.consented_farmer_ids(user, access.MANAGE_SCOPES))
    else:
        qs = qs.filter(farmer__user=user)
    return qs.first()


def record_attendance(plan: CropPlan, user, booking_id, work_date: date, present: int, note=""):
    """Upsert the headcount for one date. Returns (record, created)."""
    if not PlanBooking.objects.filter(plan=plan, booking_id=booking_id).exists():
        raise PlanRuleError(
            "That booking is not attached to this plan.", code="booking_not_in_plan"
        )
    summary = equipment.booking_summaries([booking_id]).get(str(booking_id))
    if summary is None or summary["kind"] != "labour":
        raise PlanRuleError("Only labour bookings have a headcount.", code="not_labour")
    if summary["status"] not in ("confirmed", "completed"):
        raise PlanRuleError("The crew is not confirmed yet.", code="booking_not_confirmed")
    first = datetime.fromisoformat(summary["starts_at"].replace("Z", "+00:00")).date()
    last = datetime.fromisoformat(summary["ends_at"].replace("Z", "+00:00")).date()
    if not first <= work_date <= last:
        raise PlanRuleError(
            "That date is outside the booking.", code="outside_booking",
            starts_on=first.isoformat(), ends_on=last.isoformat(),
        )  # fmt: skip
    if present > int(float(summary["quantity"] or 0)):
        raise PlanRuleError(
            "More workers than were booked.", code="more_than_booked", booked=summary["quantity"]
        )
    record, created = AttendanceRecord.objects.update_or_create(
        booking_id=booking_id, work_date=work_date,
        defaults={"plan": plan, "workers_present": present, "note": note, "recorded_by": user},
    )  # fmt: skip
    emit(
        "attendance.recorded", "fasalmitra",
        {"plan_id": str(plan.pk), "booking_id": str(booking_id), "date": work_date.isoformat(),
         "present": present},
        aggregate_type="AttendanceRecord", aggregate_id=record.pk,
    )  # fmt: skip
    return record, created


def person_days(booking_id) -> int:
    return (
        AttendanceRecord.objects.filter(booking_id=booking_id).aggregate(n=Sum("workers_present"))[
            "n"
        ]
        or 0
    )


# ---- harvest completion ------------------------------------------------------------------------


def complete_harvest(plan_id, actor, completed_on: date, farm_rows: list[dict]) -> HarvestOperation:
    """Record a finished harvest and announce it (`harvest.completed`) for other modules."""
    if not farm_rows:
        raise PlanRuleError("Say which farms were harvested.", code="no_farms")
    with transaction.atomic():
        plan = CropPlan.objects.select_for_update().get(pk=plan_id)
        if plan.farmer.user_id != actor.id:
            raise PlanRuleError("Only the farmer who owns this plan records its harvest.")
        op = HarvestOperation.objects.create(
            plan=plan, completed_on=completed_on, recorded_by=actor
        )
        seen = set()
        for row in farm_rows:
            farm = row["farm"]
            if farm.owner_id != plan.farmer_id:
                raise PlanRuleError("That is not your farm.", code="not_your_farm")
            if farm.pk in seen:
                raise PlanRuleError("List each farm once.", code="duplicate_farm")
            seen.add(farm.pk)
            HarvestOperationFarm.objects.create(
                operation=op, farm=farm, farm_name=farm.name,
                quantity=row["quantity"], unit=row["unit"],
            )  # fmt: skip
        emit(
            "harvest.completed", "fasalmitra",
            {
                "operation_id": str(op.pk), "plan_id": str(plan.pk),
                "farmer_id": str(plan.farmer_id), "crop_code": plan.crop_code,
                "completed_on": completed_on.isoformat(),
                "farms": [
                    {"farm_id": str(f.farm_id), "name": f.farm_name,
                     "quantity": str(f.quantity), "unit": f.unit.code}
                    for f in op.farms.select_related("unit")
                ],
            },
            aggregate_type="HarvestOperation", aggregate_id=op.pk,
        )  # fmt: skip
    return op


def operation_summary(operation_id) -> dict | None:
    """Cross-module read for the residue trace."""
    op = HarvestOperation.objects.select_related("plan").filter(pk=operation_id).first()
    if op is None:
        return None
    return {
        "id": str(op.pk),
        "plan_id": str(op.plan_id),
        "plan_name": op.plan.name,
        "crop": op.plan.crop_code,
        "completed_on": op.completed_on.isoformat(),
    }
