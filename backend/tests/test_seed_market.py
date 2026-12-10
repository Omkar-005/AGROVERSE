"""seed_market builds the FPO aggregation demo: one open lot, several farmers' contributions."""

from decimal import Decimal

import pytest
from django.core.management import call_command

from kisanmandi.models import Listing, SaleLot


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_seed_market_builds_a_lot_with_per_farmer_contributions_and_is_idempotent():
    call_command("seed_demo")
    call_command("seed_market")
    call_command("seed_market")  # second run changes nothing
    lot = SaleLot.objects.get(title="Nashik onion lot")
    shares = [(c.listing.farmer_id, c.quantity) for c in lot.contributions.all()]
    assert len(shares) == 4
    assert len({f for f, _ in shares}) == 4  # four different farmers
    assert sum(q for _, q in shares) == Decimal("33.000")
    assert lot.is_demo_data and SaleLot.objects.filter(title="Nashik onion lot").count() == 1
    assert Listing.objects.filter(description="Demo listing").count() == 5
    # contributions are committed against the listings, never beyond their quantity
    for c in lot.contributions.select_related("listing"):
        assert c.listing.committed_quantity <= c.listing.quantity


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_seed_market_can_be_rerun_after_the_lot_was_bought():
    call_command("seed_demo")
    call_command("seed_market")
    lot = SaleLot.objects.get(title="Nashik onion lot")
    from kisanmandi import services

    from .factories import UserFactory

    b = UserFactory(role_code="agri_buyer")
    order = services.buy_lot(lot.pk, b)
    services.transition(order.pk, "confirm", lot.fpo.admin)  # commits stock on the listings
    call_command("seed_market")  # must not raise; opens a fresh lot from what is still unsold
    assert SaleLot.objects.filter(title="Nashik onion lot", status=SaleLot.OPEN).count() == 1
    assert order.pk
