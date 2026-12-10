"""fasalmitra: crop plans tying a harvest date to the sales, machinery and labour that depend on it.

Other modules' rows are referenced by plain UUID (`booking_id`, `order_id`), never by foreign key:
module boundaries forbid importing their models, and a plan must survive their changes.
"""

from django.db import models
from django.db.models import Q

from core.models import BaseModel, Farm, FarmerProfile, Unit, User


class CropPlan(BaseModel):
    ACTIVE, CLOSED = "active", "closed"
    FARMER, ORDER = "farmer", "order"

    farmer = models.ForeignKey(FarmerProfile, on_delete=models.CASCADE, related_name="crop_plans")
    farm = models.ForeignKey(
        Farm, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    crop_code = models.CharField(max_length=40)
    name = models.CharField(max_length=120, blank=True)
    sowing_date = models.DateField(null=True, blank=True)
    # Changed only through services.change_harvest_date (named action), never by a plain edit.
    harvest_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, default=ACTIVE)
    source = models.CharField(
        max_length=10, default=FARMER
    )  # "order": created from order.confirmed
    # Snapshot of free machinery near the farm for the harvest window, from khetisadhan.services.
    suggested_machinery = models.JSONField(default=list, blank=True)

    class Meta:
        indexes = [models.Index(fields=["farmer", "status"])]


class PlanBooking(BaseModel):
    """A khetisadhan booking (machinery or labour) that depends on this plan's harvest date."""

    plan = models.ForeignKey(CropPlan, on_delete=models.CASCADE, related_name="plan_bookings")
    booking_id = models.UUIDField(unique=True)  # one booking depends on one plan
    purpose = models.CharField(max_length=60, blank=True)


class SaleCommitment(BaseModel):
    """Produce promised to a buyer by a confirmed order (from the order.confirmed event)."""

    plan = models.ForeignKey(CropPlan, on_delete=models.CASCADE, related_name="commitments")
    order_id = models.UUIDField()
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "order_id"], name="commitment_one_per_plan_order"
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="commitment_quantity_positive"
            ),
        ]


class HarvestDateChange(BaseModel):
    plan = models.ForeignKey(CropPlan, on_delete=models.CASCADE, related_name="date_changes")
    old_date = models.DateField(null=True, blank=True)
    new_date = models.DateField()
    reason = models.CharField(max_length=300, blank=True)
    changed_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    flagged_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]


class AttendanceRecord(BaseModel):
    """Workers present on one date against a labour booking (by id; the booking is khetisadhan's).

    Recorded by the farmer or an FPO coordinator with manage consent. Re-recording a date fixes it
    in place (one row per booking and date). Person-days feed the plan's view of work completion."""

    plan = models.ForeignKey(CropPlan, on_delete=models.CASCADE, related_name="attendance")
    booking_id = models.UUIDField()
    work_date = models.DateField()
    workers_present = models.PositiveIntegerField()
    note = models.CharField(max_length=300, blank=True)
    recorded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["work_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["booking_id", "work_date"], name="attendance_one_per_booking_date"
            ),
        ]


class HarvestOperation(BaseModel):
    """A harvest that has been carried out: when, and how much came off which farms."""

    plan = models.ForeignKey(CropPlan, on_delete=models.CASCADE, related_name="harvests")
    completed_on = models.DateField()
    recorded_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-completed_on", "-created_at"]


class HarvestOperationFarm(BaseModel):
    operation = models.ForeignKey(HarvestOperation, on_delete=models.CASCADE, related_name="farms")
    farm = models.ForeignKey(Farm, on_delete=models.PROTECT, related_name="+")
    farm_name = models.CharField(max_length=120)  # as it was at harvest time
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["operation", "farm"], name="harvest_one_row_per_farm"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="harvest_quantity_positive"),
        ]
