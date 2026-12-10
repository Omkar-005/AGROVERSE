"""avsheshsetu: crop residue batches, each traceable to the harvest and farms it came from.

The source is a snapshot taken from the `harvest.completed` event (plain UUIDs and the farm names as
they were at harvest), so a batch keeps its provenance if a plan or farm is edited later and no
other module's tables are involved."""

from django.db import models
from django.db.models import Q

from core.models import BaseModel, FarmerProfile, Unit


class ResidueBatch(BaseModel):
    NEW = "new"
    STATUSES = [(NEW, "New")]

    farmer = models.ForeignKey(
        FarmerProfile, on_delete=models.CASCADE, related_name="residue_batches"
    )
    harvest_operation_id = models.UUIDField(unique=True)  # one harvest, one batch
    plan_id = models.UUIDField()
    crop_code = models.CharField(max_length=40)
    completed_on = models.DateField()
    status = models.CharField(max_length=10, choices=STATUSES, default=NEW)
    # Declared by the farmer (no residue ratio is invented here).
    quantity = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    unit = models.ForeignKey(
        Unit, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # Free collection vehicles near the first farm after the harvest, from khetisadhan.services.
    suggested_vehicles = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-completed_on", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__isnull=True, unit__isnull=True)
                | Q(quantity__gt=0, unit__isnull=False),
                name="residue_quantity_has_unit",
            ),
        ]


class ResidueBatchSource(BaseModel):
    """One farm the batch came from, with what was harvested there."""

    batch = models.ForeignKey(ResidueBatch, on_delete=models.CASCADE, related_name="sources")
    farm_id = models.UUIDField()
    farm_name = models.CharField(max_length=120)
    harvested_quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "farm_id"], name="residue_source_one_per_farm"
            ),
        ]
