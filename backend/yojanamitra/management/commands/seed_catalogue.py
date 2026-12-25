# ruff: noqa: E501
"""Seed the information-only scheme catalogue from docs/SCHEME_SOURCES.md.

Every entry below was read by hand from the official page in its `official_url` on the date in
`READ`, and is recorded in docs/SCHEME_SOURCES.md with the facts used. Nothing here may be written
from memory, and nothing may be added here that is not in SCHEME_SOURCES.md first. The benefit text
is one short line in our own words; the figures are the source's.

Re-running is safe: rows are matched on a uuid5 of the code and updated in place, and a row whose
code is no longer in `CATALOGUE` is removed, so the table always equals this list. The hand-verified
`Scheme` registry is not touched.
"""

import uuid
from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from yojanamitra.models import CatalogueScheme

NAMESPACE = uuid.UUID("b3c1a8d0-5e7f-5a24-8c19-2f6d9e04b7a1")
READ = date(2026, 12, 20)

MAFW = "Ministry of Agriculture & Farmers Welfare"
MH = "Agriculture Department, Maharashtra"
PIB = "https://pib.gov.in/PressReleasePage.aspx?PRID="
MAHADBT = "https://mahadbt.maharashtra.gov.in/Farmer/SchemeData/SchemeData?str=E9DDFA703C38E51A"
HAS_FARM = "has_farm"
SMALL_FARM = "small_farm"

CATALOGUE = [
    {
        "code": "kcc",
        "name": "Kisan Credit Card",
        "department": MAFW,
        "level": "central",
        "benefit_text": "Short-term farm loans on a card; repaid on time, the effective interest is "
        "4% a year, and loans up to ₹2 lakh need no collateral.",
        "tags": [HAS_FARM, "credit", "loan"],
        "official_url": PIB + "2132139",
        "source_name": "PIB release 2132139, 28 May 2025",
    },
    {
        "code": "soil_health_card",
        "name": "Soil Health Card",
        "department": MAFW,
        "level": "central",
        "benefit_text": "A card showing the nutrient status of your soil and the fertiliser doses "
        "advised to improve it.",
        "tags": [HAS_FARM, "soil", "fertiliser"],
        "official_url": PIB + "1947891",
        "source_name": "PIB release 1947891, 11 Aug 2023",
    },
    {
        "code": "enam",
        "name": "e-NAM (National Agriculture Market)",
        "department": MAFW,
        "level": "central",
        "benefit_text": "An online platform linking mandis, so farmers can reach buyers beyond the "
        "local mandi, with transparent price discovery.",
        "tags": [HAS_FARM, "market", "mandi", "sell"],
        "official_url": PIB + "2251543",
        "source_name": "PIB backgrounder 2251543, 13 Apr 2026",
    },
    {
        "code": "pkvy",
        "name": "Paramparagat Krishi Vikas Yojana (organic farming)",
        "department": MAFW,
        "level": "central",
        "benefit_text": "₹31,500 a hectare over three years for farmers who adopt organic farming, "
        "covering inputs, marketing, certification and training.",
        "tags": [HAS_FARM, "organic"],
        "official_url": PIB + "2175205",
        "source_name": "PIB backgrounder 2175205, 6 Oct 2025",
    },
    {
        "code": "aif",
        "name": "Agriculture Infrastructure Fund",
        "department": "Department of Agriculture, Cooperation & Farmers' Welfare",
        "level": "central",
        "benefit_text": "Bank loans for post-harvest projects such as warehouses, cold chains and "
        "sorting units, with 3% a year interest subvention on up to ₹2 crore for up to 7 years.",
        "tags": ["storage", "post-harvest", "loan", "fpo", "group"],
        "official_url": "https://pmkisan.gov.in/Documents/Operational%20Guidelines%20of%20Financing"
        "%20Facility%20under%20Agriculture%20Infrastructure%20Fund.pdf",
        "source_name": "Scheme guidelines (Dept of Agriculture, Cooperation & Farmers' Welfare); "
        "PIB release 1733828, 8 Jul 2021",
    },
    {
        "code": "pm_kmy",
        "name": "PM Kisan Maan-Dhan Yojana (farmer pension)",
        "department": MAFW,
        "level": "central",
        "benefit_text": "A voluntary pension: pay ₹55 to ₹200 a month from age 18 to 40 and receive "
        "₹3,000 a month after age 60.",
        "tags": [SMALL_FARM, "pension"],
        "official_url": PIB + "2053142",
        "source_name": "PIB release 2053142, 9 Sep 2024",
    },
    {
        "code": "pmfme",
        "name": "PM Formalisation of Micro Food Processing Enterprises",
        "department": "Ministry of Food Processing Industries",
        "level": "central",
        "benefit_text": "A credit-linked subsidy of 35% of project cost, up to ₹10 lakh per unit, "
        "for micro food processing units; groups can get support for shared facilities.",
        "tags": ["food-processing", "business", "fpo", "shg", "group"],
        "official_url": PIB + "2198685",
        "source_name": "PIB release 2198685, 4 Dec 2025",
    },
    {
        "code": "pm_rkvy",
        "name": "PM Rashtriya Krishi Vikas Yojana",
        "department": MAFW,
        "level": "central",
        "benefit_text": "An umbrella scheme run through State governments to promote sustainable "
        "agriculture; States choose how funds are shared between its components.",
        "tags": [HAS_FARM, "sustainable"],
        "official_url": PIB + "2061649",
        "source_name": "PIB release 2061649, 3 Oct 2024",
    },
    {
        "code": "nmsa",
        "name": "National Mission for Sustainable Agriculture",
        "department": MAFW,
        "level": "central",
        "benefit_text": "A mission supporting integrated farming, soil and moisture conservation, "
        "soil health management, efficient water use and rainfed farming.",
        "tags": [HAS_FARM, "soil", "sustainable", "rainfed"],
        "official_url": PIB + "1556469",
        "source_name": "PIB release 1556469, 18 Dec 2018",
    },
    {
        "code": "mh_rad",
        "name": "Rainfed Area Development (PMRKVY), Maharashtra",
        "department": MH,
        "level": "maharashtra",
        "benefit_text": "Up to ₹30,000 per farm family for integrated farming and allied activities "
        "such as beekeeping or fishery in rainfed clusters.",
        "tags": [HAS_FARM, "rainfed", "integrated-farming"],
        "official_url": MAHADBT + "1DD809A4CDCCB84A",
        "source_name": "MahaDBT farmer portal, Agriculture Department",
    },
    {
        "code": "mh_apghat",
        "name": "Gopinath Munde Shetkari Apghat Suraksha Sanugrah Anudan Yojana",
        "department": MH,
        "level": "maharashtra",
        "benefit_text": "Accident cover for farmers: ₹2 lakh on death, and ₹1 lakh or ₹2 lakh for "
        "disablement.",
        "tags": [HAS_FARM, "accident", "insurance"],
        "official_url": MAHADBT + "41E9076B9F87E641",
        "source_name": "MahaDBT farmer portal, Agriculture Department",
    },
    {
        "code": "mh_solar_fence",
        "name": "Jan-Van Vikas solar fencing, Maharashtra",
        "department": MH,
        "level": "maharashtra",
        "benefit_text": "The forest department pays 75% of a solar fence, up to ₹15,000, for farms in "
        "villages near some tiger reserve buffer zones.",
        "tags": ["crop-protection", "fence", "forest-fringe"],
        "official_url": MAHADBT + "BCB57D16990D3318",
        "source_name": "MahaDBT farmer portal, Agriculture Department",
    },
]


def entry_id(code: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, code)


class Command(BaseCommand):
    help = "Seed the information-only scheme catalogue (idempotent; removes entries not listed)."

    @transaction.atomic
    def handle(self, *args, **options):
        codes = [e["code"] for e in CATALOGUE]
        for spec in CATALOGUE:
            fields = {k: v for k, v in spec.items() if k != "code"}
            CatalogueScheme.objects.update_or_create(
                id=entry_id(spec["code"]),
                defaults={
                    "code": spec["code"],
                    "source_read_on": READ,
                    "is_active": True,
                    **fields,
                },
            )
        removed, _ = CatalogueScheme.objects.exclude(code__in=codes).delete()
        self.stdout.write(f"catalogue: {len(codes)} entries, {removed} removed")
