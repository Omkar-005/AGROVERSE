"""avsheshsetu rules. Other modules are reached only through their `services`."""

from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction

from core.models import Farm, Unit
from fasalmitra import services as plans
from khetisadhan import services as equipment

from .models import ResidueBatch, ResidueBatchSource

VEHICLES = ["transport_vehicle"]
COLLECTION_WINDOW_DAYS = 3


class ResidueError(Exception):
    def __init__(self, message, code=None, **params):
        super().__init__(message)
        self.code = code
        self.params = params


def record_harvest_completed(payload: dict) -> ResidueBatch | None:
    """harvest.completed -> one batch for the operation. Replaying the event changes nothing."""
    op_id = payload["operation_id"]
    existing = ResidueBatch.objects.filter(harvest_operation_id=op_id).first()
    if existing:
        return existing
    farm_rows = payload["farms"]
    completed_on = datetime.fromisoformat(payload["completed_on"]).date()
    first = Farm.objects.filter(pk=farm_rows[0]["farm_id"]).first() if farm_rows else None
    start = datetime.combine(completed_on, time(0), UTC)
    vehicles = equipment.available_machinery(
        VEHICLES, start, start + timedelta(days=COLLECTION_WINDOW_DAYS),
        near=first.location if first else None,
    )  # fmt: skip
    try:
        with transaction.atomic():
            batch = ResidueBatch.objects.create(
                farmer_id=payload["farmer_id"], harvest_operation_id=op_id,
                plan_id=payload["plan_id"], crop_code=payload["crop_code"],
                completed_on=completed_on, suggested_vehicles=vehicles,
            )  # fmt: skip
            units = {
                u.code: u for u in Unit.objects.filter(code__in={f["unit"] for f in farm_rows})
            }
            for f in farm_rows:
                ResidueBatchSource.objects.create(
                    batch=batch, farm_id=f["farm_id"], farm_name=f["name"],
                    harvested_quantity=Decimal(f["quantity"]), unit=units[f["unit"]],
                )  # fmt: skip
    except IntegrityError:  # a concurrent delivery of the same event won
        return ResidueBatch.objects.get(harvest_operation_id=op_id)
    return batch


def declare_quantity(batch: ResidueBatch, quantity: Decimal, unit: Unit) -> ResidueBatch:
    if quantity <= 0:
        raise ResidueError("The quantity must be more than zero.", code="quantity_positive")
    batch.quantity, batch.unit = quantity, unit
    batch.save(update_fields=["quantity", "unit", "updated_at"])
    return batch


def trace(batch: ResidueBatch) -> dict:
    """Where this batch came from: the harvest operation (read through fasalmitra's services) and
    each farm with what it gave."""
    operation = plans.operation_summary(batch.harvest_operation_id) or {
        "id": str(batch.harvest_operation_id),
        "plan_id": str(batch.plan_id),
        "plan_name": "",
        "crop": batch.crop_code,
        "completed_on": batch.completed_on.isoformat(),
    }
    return {
        "batch_id": str(batch.pk),
        "harvest_operation": operation,
        "farms": [
            {
                "farm_id": str(s.farm_id), "name": s.farm_name,
                "harvested_quantity": f"{s.harvested_quantity:.3f}", "unit": s.unit.code,
            }
            for s in batch.sources.select_related("unit")
        ],
    }  # fmt: skip
