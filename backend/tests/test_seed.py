import pytest
from django.core.management import call_command

from core.models import FPO, Farm, FarmerProfile, FPOMembership, User

pytestmark = pytest.mark.django_db


def test_seed_demo_creates_nashik_dataset_all_flagged_and_is_idempotent():
    call_command("seed_demo")
    counts = {
        role: User.objects.filter(role__code=role).count()
        for role in [
            "farmer",
            "fpo",
            "agri_buyer",
            "industrial_buyer",
            "machinery_provider",
            "labour_provider",
        ]  # fmt: skip
    }
    assert counts["farmer"] == 100
    assert counts["fpo"] == 1
    assert counts["agri_buyer"] == 3
    assert counts["industrial_buyer"] == 2
    assert counts["machinery_provider"] >= 3
    assert counts["labour_provider"] >= 3
    assert FPO.objects.count() == 1
    assert Farm.objects.count() >= 100
    for model in (User, FarmerProfile, Farm, FPO, FPOMembership):
        assert not model.objects.filter(is_demo_data=False).exists(), model
    before = (User.objects.count(), Farm.objects.count(), FPOMembership.objects.count())
    call_command("seed_demo")
    assert before == (User.objects.count(), Farm.objects.count(), FPOMembership.objects.count())
    # Farms sit in the Nashik area.
    lngs = [f.location.x for f in Farm.objects.all()]
    lats = [f.location.y for f in Farm.objects.all()]
    assert 73.4 < min(lngs) and max(lngs) < 74.2
    assert 19.6 < min(lats) and max(lats) < 20.4
