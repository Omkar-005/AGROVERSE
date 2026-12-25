"""yojanamitra information-only catalogue.

Each guard asserts presence before absence: an empty catalogue satisfies every "no verdict, no bad
link" check, so every such test first proves entries exist. The guards were each proved by breaking
what they watch (see docs/TEST_STATUS.md).
"""

import re
from datetime import date
from decimal import Decimal
from io import StringIO
from urllib.parse import urlparse

import pytest
from django.core.management import call_command

from core.models import Unit
from yojanamitra import catalogue
from yojanamitra.management.commands import seed_catalogue
from yojanamitra.models import CatalogueScheme, Scheme
from yojanamitra.serializers import CatalogueSchemeSerializer

from .conftest import client_for
from .factories import FarmerProfileFactory, FarmFactory, UserFactory

pytestmark = pytest.mark.django_db

OFFICIAL_HOSTS = {"pib.gov.in", "mahadbt.maharashtra.gov.in", "pmkisan.gov.in"}
VERDICT_WORDS = re.compile(
    r"\b(eligible|eligibility|likely|qualif\w*|entitled|approved for you)\b", re.I
)


@pytest.fixture
def seeded(db):
    call_command("seed_catalogue", stdout=StringIO())
    rows = list(CatalogueScheme.objects.all())
    # Presence guard for everything below.
    assert len(rows) >= 10, [r.code for r in rows]
    return rows


def farmer_with_farms(*areas_ha):
    farmer = FarmerProfileFactory()
    hectare = Unit.objects.get(code="hectare")
    for a in areas_ha:
        FarmFactory(
            owner=farmer,
            area=None if a is None else Decimal(str(a)),
            area_unit=None if a is None else hectare,
        )
    return farmer


# ---- no verdicts ----------------------------------------------------------------------------


def test_no_entry_carries_a_verdict(seeded):
    exposed = set(CatalogueSchemeSerializer.Meta.fields)
    assert {"code", "name", "benefit_text", "official_url", "source_name"} <= exposed
    assert not {f for f in exposed if re.search(r"verdict|eligib|summary|outcome|score|rule", f)}
    model_fields = {f.name for f in CatalogueScheme._meta.get_fields()}
    assert not {f for f in model_fields if re.search(r"verdict|eligib|outcome|score|rule", f)}
    for row in seeded:
        text = f"{row.name} {row.benefit_text}"
        assert not VERDICT_WORDS.search(text), (row.code, text)


def test_catalogue_is_separate_from_the_rule_checked_schemes(seeded):
    call_command("seed_schemes")
    before = Scheme.objects.count()
    assert before >= 6
    call_command("seed_catalogue", stdout=StringIO())
    assert Scheme.objects.count() == before
    assert not {r.code for r in seeded} & set(Scheme.objects.values_list("code", flat=True))


# ---- sources --------------------------------------------------------------------------------


def test_every_entry_has_an_official_url_and_a_read_date(seeded):
    for row in seeded:
        url = urlparse(row.official_url)
        assert url.scheme == "https" and url.hostname in OFFICIAL_HOSTS, row.code
        assert row.source_name.strip(), row.code
        assert date(2026, 12, 1) <= row.source_read_on <= date.today(), row.code
        assert 10 <= len(row.benefit_text) <= 300, row.code


def test_no_personal_data_goes_into_any_link(seeded):
    spec = {e["code"]: e["official_url"] for e in seed_catalogue.CATALOGUE}
    assert set(spec) == {r.code for r in seeded}
    farmer = farmer_with_farms(1)
    username = farmer.user.username
    data = client_for(farmer.user).get("/api/v1/schemes/catalogue/").json()
    assert len(data["entries"]) >= 10
    for entry in data["entries"]:
        assert entry["official_url"] == spec[entry["code"]]  # a fixed string, never built per user
        assert username not in entry["official_url"]
        assert str(farmer.pk) not in entry["official_url"]


# ---- seed -----------------------------------------------------------------------------------


def test_seed_is_idempotent(seeded):
    first = {r.code: (r.id, r.name, r.benefit_text, r.official_url, r.tags) for r in seeded}
    call_command("seed_catalogue", stdout=StringIO())
    call_command("seed_catalogue", stdout=StringIO())
    again = {
        r.code: (r.id, r.name, r.benefit_text, r.official_url, r.tags)
        for r in CatalogueScheme.objects.all()
    }
    assert again == first
    assert CatalogueScheme.objects.count() == len(seed_catalogue.CATALOGUE)


def test_seed_removes_entries_that_are_no_longer_listed(seeded):
    CatalogueScheme.objects.create(
        code="stale",
        name="Stale",
        department="x",
        level="central",
        benefit_text="old line here",
        official_url="https://pib.gov.in/x",
        source_name="x",
        source_read_on=date(2026, 12, 20),
    )
    assert CatalogueScheme.objects.filter(code="stale").exists()
    call_command("seed_catalogue", stdout=StringIO())
    assert not CatalogueScheme.objects.filter(code="stale").exists()
    assert CatalogueScheme.objects.count() == len(seed_catalogue.CATALOGUE)


# ---- suggestions ----------------------------------------------------------------------------


def test_a_farmer_with_nothing_recorded_gets_no_suggestions(seeded):
    farmer = FarmerProfileFactory()  # no farm at all
    assert catalogue.profile_facts(farmer) == set()
    data = client_for(farmer.user).get("/api/v1/schemes/catalogue/").json()
    assert len(data["entries"]) == len(seeded)  # the entries are there for search
    assert data["suggested"] == []


def test_a_farm_matches_the_has_farm_tags_only(seeded):
    farmer = farmer_with_farms(5)
    data = client_for(farmer.user).get("/api/v1/schemes/catalogue/").json()
    suggested = set(data["suggested"])
    assert {"kcc", "soil_health_card", "mh_apghat"} <= suggested
    assert "pm_kmy" not in suggested  # 5 ha is not a small farm
    assert "aif" not in suggested and "mh_solar_fence" not in suggested  # search-only tags
    by_code = {r.code: r for r in seeded}
    assert all(catalogue.HAS_FARM in by_code[c].tags for c in suggested)


def test_small_farm_tag_needs_known_areas_adding_to_two_hectares_or_less(seeded):
    small = {
        c
        for c in client_for(farmer_with_farms(1.2, 0.8).user)
        .get("/api/v1/schemes/catalogue/")
        .json()["suggested"]
    }
    assert "pm_kmy" in small
    assert "pm_kmy" not in set(
        client_for(farmer_with_farms(1.2, 0.9).user)
        .get("/api/v1/schemes/catalogue/")
        .json()["suggested"]
    )
    # An unknown area is unknown, never zero.
    assert "pm_kmy" not in set(
        client_for(farmer_with_farms(None).user)
        .get("/api/v1/schemes/catalogue/")
        .json()["suggested"]
    )


def test_inactive_entries_are_not_shown(seeded):
    CatalogueScheme.objects.filter(code="kcc").update(is_active=False)
    farmer = farmer_with_farms(5)
    data = client_for(farmer.user).get("/api/v1/schemes/catalogue/").json()
    assert len(data["entries"]) == len(seeded) - 1
    assert "kcc" not in {e["code"] for e in data["entries"]} | set(data["suggested"])


def test_only_a_farmer_may_read_the_catalogue(seeded):
    buyer = UserFactory(role_code="agri_buyer")
    assert client_for(buyer).get("/api/v1/schemes/catalogue/").status_code == 403
    assert client().get("/api/v1/schemes/catalogue/").status_code in (401, 403)


def client():
    from rest_framework.test import APIClient

    return APIClient()
