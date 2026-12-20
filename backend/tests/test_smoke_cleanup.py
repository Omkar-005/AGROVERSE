"""The smoke journey must not leave real-looking listings behind.

Presence before absence: each "the normal listing is untouched" check first proves the smoke
listings were found and changed.
"""

from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from kisanmandi.management.commands.close_smoke_listings import (
    SMOKE_DESCRIPTION,
    smoke_listings,
)
from kisanmandi.models import Listing

from .factories import FarmerProfileFactory
from .test_kisanmandi import make_listing

pytestmark = pytest.mark.django_db

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "smoke_prod.py"


def run():
    out = StringIO()
    call_command("close_smoke_listings", stdout=out)
    return out.getvalue().strip()


def smoke(by_description=True):
    farmer = FarmerProfileFactory()
    if not by_description:
        farmer.user.name = "Smoke Farmer"
        farmer.user.save(update_fields=["name"])
    listing = make_listing(farmer=farmer)
    if by_description:
        Listing.objects.filter(pk=listing.pk).update(description=SMOKE_DESCRIPTION)
    return listing


def test_smoke_listings_are_closed_and_marked_demo_and_real_ones_are_not_touched():
    a, b = smoke(True), smoke(False)
    real = make_listing()  # an ordinary open listing from an ordinary farmer
    assert len(smoke_listings()) == 2  # present first: both smoke listings are found
    assert Listing.objects.get(pk=a.pk).status == Listing.OPEN

    assert run() == "closed 2, already closed 0, marked demo 2, skipped 0"
    for pk in (a.pk, b.pk):
        row = Listing.objects.get(pk=pk)
        assert row.status == Listing.CLOSED and row.is_demo_data is True
    untouched = Listing.objects.get(pk=real.pk)
    assert untouched.status == Listing.OPEN and untouched.is_demo_data is False


def test_running_it_twice_changes_nothing_the_second_time():
    smoke(True)
    assert run() == "closed 1, already closed 0, marked demo 1, skipped 0"
    assert run() == "closed 0, already closed 1, marked demo 0, skipped 0"
    assert Listing.objects.filter(status=Listing.CLOSED, is_demo_data=True).count() == 1


def test_the_smoke_script_cleans_up_after_itself():
    if not SCRIPT.exists():
        pytest.skip("scripts/ is not mounted; run with -v ./scripts:/scripts:ro")
    src = SCRIPT.read_text(encoding="utf-8")
    assert len(src) > 1000  # presence first: the script was read
    assert SMOKE_DESCRIPTION in src  # the marker the command looks for is what the script writes
    assert '"close_smoke_listings"' in src  # it runs the command
    assert "/close/" in src  # and the app's own close action
    assert "finally:" in src  # even when a step failed
    assert 'CLEANUP["listings"].append' in src
