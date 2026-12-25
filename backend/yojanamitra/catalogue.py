"""Suggestions from the information-only catalogue.

A catalogue entry is suggested only when one of its tags matches a fact that is already in the
farmer's profile or farms. The matching is a plain lookup in `TAG_FACTS`; it computes no score and
no verdict, and an entry whose tags match nothing is shown only through search.

Crop type is not in this list on purpose: the farmer's crops live in other modules, and this module
may not read their models (docs/CLAUDE rule on module boundaries).
"""

from decimal import Decimal

from core.models import FarmerProfile

from .models import CatalogueScheme
from .services import area_in_hectares

# The only tags the profile can answer. Everything else is search-only.
HAS_FARM = "has_farm"
SMALL_FARM = "small_farm"  # farms add up to 2 hectares or less
SMALL_FARM_MAX_HA = Decimal("2")
TAG_FACTS = (HAS_FARM, SMALL_FARM)


def profile_facts(farmer: FarmerProfile) -> set[str]:
    """Which of `TAG_FACTS` hold for this farmer, from what is already recorded."""
    farms = list(farmer.farms.select_related("area_unit"))
    facts: set[str] = set()
    if farms:
        facts.add(HAS_FARM)
    areas = [area_in_hectares(f.area, f.area_unit) for f in farms]
    # Only when every farm has an area: a missing area is unknown, never zero.
    if farms and all(a is not None for a in areas) and sum(areas) <= SMALL_FARM_MAX_HA:
        facts.add(SMALL_FARM)
    return facts


def active_entries():
    return CatalogueScheme.objects.filter(is_active=True)


def suggested_codes(farmer: FarmerProfile) -> list[str]:
    facts = profile_facts(farmer)
    if not facts:
        return []
    return [e.code for e in active_entries() if facts.intersection(e.tags)]
