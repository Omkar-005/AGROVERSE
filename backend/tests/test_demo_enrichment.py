"""The extended demo workflow is additive, flagged, and safe to re-run."""

import pytest
from django.core.management import call_command

from core.models import Payment
from fasalmitra.models import CropPlan
from kisanmandi.models import Order, ProcurementRequirement
from khetisadhan.models import Resource


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_demo_enrichment_is_complete_flagged_and_idempotent():
    call_command("seed_demo")
    call_command("seed_market")
    call_command("seed_equipment")

    call_command("seed_demo_enrichment")
    call_command("seed_demo_enrichment")

    assert CropPlan.objects.filter(is_demo_data=True).count() == 100
    assert ProcurementRequirement.objects.filter(is_demo_data=True).count() >= 2
    assert Order.objects.filter(is_demo_data=True).count() == 2
    assert Payment.objects.filter(is_demo_data=True).count() == 2
    assert not CropPlan.objects.filter(is_demo_data=False).exists()
    for username in ("demo_machine_1", "demo_machine_2", "demo_labour_1", "demo_labour_2"):
        assert Resource.objects.filter(owner__username=username, is_demo_data=True).exists()

    orders = Order.objects.filter(is_demo_data=True).prefetch_related("lines")
    assert all(order.status == Order.CONFIRMED for order in orders)
    assert all(order.payable_id for order in orders)
    assert all(order.payable.amount_paid > 0 for order in orders)
