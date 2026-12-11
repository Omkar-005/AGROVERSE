"""Seed the scheme registry from docs/SCHEME_SOURCES.md.

Every row here corresponds to a document somebody opened and read, recorded in that file with its
title, identifier and the date it was read. Nothing in this command may be written from memory, and
nothing may be added here that is not in SCHEME_SOURCES.md first.

`is_demo_data` is False on these rows, unlike every other seeded record in the project. They are not
fabricated demonstration data; they are published government facts with a citation attached, and
marking them demo would tell the UI to warn that they are not real. The demo-data rule exists so
invented records never look real - these records are real, and the honesty requirement is met by
`source_citation`, `source_read_on` and the per-rule `source_clause` instead.

Re-running is safe: rows are matched on their stable UUID and updated in place.
"""

import uuid
from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from yojanamitra import rules as rule_registry
from yojanamitra.models import Scheme, SchemeRule

NAMESPACE = uuid.UUID("6f1d7f8a-2e4b-5c7a-9d31-4b8e2f0a1c63")

# Read dates come from docs/SCHEME_SOURCES.md, not from today.
READ_2026_12_10 = date(2026, 12, 10)
READ_2026_12_11 = date(2026, 12, 11)

# A season's notification and cut-off dates move every year; the registry should not be trusted on
# those past this date without re-reading the source.
RECHECK_2027_05_31 = date(2027, 5, 31)


def _no(question: str, remediable: bool = False) -> dict:
    """A disqualifying declaration: "yes" excludes, "no" satisfies, unanswered stays unknown."""
    return {
        "question": question,
        "fail_answers": ["yes"],
        "pass_answers": ["no"],
        "remediable": remediable,
    }


def _yes(question: str, remediable: bool = True) -> dict:
    """A prerequisite: "yes" satisfies, "no" is a fixable gap, not a disqualification."""
    return {
        "question": question,
        "fail_answers": ["no"],
        "pass_answers": ["yes"],
        "remediable": remediable,
    }


SCHEMES: list[dict] = [
    {
        "code": "smam",
        "name": "SMAM - Sub-Mission on Agricultural Mechanization (individual farm machinery)",
        "authority": "Ministry of Agriculture & Farmers Welfare",
        "level": Scheme.CENTRAL,
        "state": "",
        "status": Scheme.ACTIVE,
        "source_citation": (
            "Sub-Mission on Agricultural Mechanization, Operational Guidelines 2026 "
            "(Revised August 2026), component 4.1(a), agrimachinery.nic.in"
        ),
        "source_read_on": READ_2026_12_10,
        "recheck_before": RECHECK_2027_05_31,
        "apply_url": "https://agrimachinery.nic.in/Index/Index",
        "benefits": ["rate_small_marginal", "rate_other", "machine_ceiling_annexure"],
        "documents": ["aadhaar", "land_record", "photo", "bank_passbook", "id_proof", "caste"],
        "unknowns": ["machine_ceilings_not_transcribed", "no_closing_date", "threshold_not_stated"],
        "rules": [
            ("has_cultivable_land", {}, "SMAM Operational Guidelines 2026, 4.1(a)"),
            ("declaration", _yes("aadhaar_seeded_bank"), "SMAM DBT portal registration"),
        ],
    },
    {
        "code": "pmksy_pdmc",
        "name": "PMKSY Per Drop More Crop (micro irrigation)",
        "authority": "Ministry of Agriculture & Farmers Welfare",
        "level": Scheme.CENTRAL,
        "state": "",
        "status": Scheme.ACTIVE,
        "source_citation": (
            "Operational Guidelines of Per Drop More Crop 2023, pmksy.gov.in/microirrigation"
        ),
        "source_read_on": READ_2026_12_10,
        "recheck_before": RECHECK_2027_05_31,
        "apply_url": "https://pmksy.gov.in/microirrigation/Guideline.aspx",
        "benefits": ["rate_small_marginal_55", "rate_other_45", "unit_cost_ceilings"],
        "documents": ["aadhaar", "land_record"],
        "unknowns": ["application_route_not_found"],
        "rules": [
            ("has_cultivable_land", {}, "PDMC Operational Guidelines 2023"),
            (
                "operational_area_below",
                {"threshold_ha": "5.0"},
                "PDMC Operational Guidelines 2023: capped at 5 ha per beneficiary",
            ),
        ],
    },
    {
        "code": "mahadbt_mechanization",
        "name": "MahaDBT - State Agriculture Mechanization",
        "authority": "Government of Maharashtra, Department of Agriculture",
        "level": Scheme.STATE,
        "state": "Maharashtra",
        "status": Scheme.STATUS_UNKNOWN,
        "source_citation": (
            "mahadbt.maharashtra.gov.in farmer scheme pages for State Agriculture Mechanization "
            "and the Sub-mission on Farm Mechanization, read without login"
        ),
        "source_read_on": READ_2026_12_10,
        "recheck_before": RECHECK_2027_05_31,
        "apply_url": "https://mahadbt.maharashtra.gov.in/Farmer/Login/Login",
        "benefits": ["one_component_only", "ten_year_repeat_bar"],
        "documents": [
            "aadhaar",
            "seven_twelve",
            "eight_a",
            "quotation",
            "caste",
            "self_declaration",
        ],
        "unknowns": ["subsidy_percent_not_published", "portal_reopening_date"],
        "rules": [
            ("has_cultivable_land", {}, "MahaDBT scheme page: 7/12 and 8-A required"),
            ("declaration", _yes("aadhaar_seeded_bank"), "MahaDBT: Farmer ID and Aadhaar"),
        ],
    },
    {
        "code": "pm_kisan",
        "name": "PM-KISAN - Pradhan Mantri Kisan Samman Nidhi",
        "authority": "Ministry of Agriculture & Farmers Welfare (central sector, 100% GoI funded)",
        "level": Scheme.CENTRAL,
        "state": "",
        "status": Scheme.ACTIVE,
        "source_citation": (
            "PM-KISAN Operational Guidelines, Revised as on 29.03.2020, pmkisan.gov.in; "
            "exclusion list cross-read against PIB Release ID 1575610 (25 Jun 2019); "
            "instalment and e-KYC facts from PIB Release ID 2330414 (30 Oct 2026); "
            "continuation to 2030-31 from PIB Release ID 2292437 (31 Jul 2026)"
        ),
        "source_read_on": READ_2026_12_11,
        "recheck_before": None,
        "apply_url": "https://pmkisan.gov.in/",
        "benefits": ["rs_6000_three_instalments", "dbt_to_aadhaar_seeded_account"],
        # The only scheme here that publishes an AMOUNT rather than a percentage subsidy. Sorting
        # inside a group uses it; every other scheme leaves it null and sorts after, rather than
        # being given a guessed figure that would outrank a real one.
        "benefit_value_rs": "6000.00",
        "benefit_period_i18n_key": "schemes.periods.per_year",
        "documents": ["aadhaar", "land_record", "bank_passbook"],
        "unknowns": ["amendments_after_2020_not_checked", "no_application_dates_stated"],
        "rules": [
            # Section 5.1: benefit only to families whose names are in the land records.
            ("has_cultivable_land", {}, "PM-KISAN Operational Guidelines 5.1"),
            ("declaration", _no("institutional_holder"), "PM-KISAN Operational Guidelines 4.1(a)"),
            (
                "declaration",
                _no("family_political_office"),
                "PM-KISAN Operational Guidelines 4.1(b)(i)-(ii)",
            ),
            (
                "declaration",
                {
                    "question": "family_govt_employment",
                    # Multi Tasking Staff, Class IV and Group D are excepted by the clause itself.
                    "fail_answers": ["other"],
                    "pass_answers": ["none", "group_d_mts"],
                    "remediable": False,
                },
                "PM-KISAN Operational Guidelines 4.1(b)(iii)",
            ),
            (
                "declaration",
                _no("family_pension_10k"),
                "PM-KISAN Operational Guidelines 4.1(b)(iv)",
            ),
            ("declaration", _no("family_income_tax"), "PM-KISAN Operational Guidelines 4.1(b)(v)"),
            (
                "declaration",
                _no("family_registered_professional"),
                "PM-KISAN Operational Guidelines 4.1(b)(vi)",
            ),
            ("declaration", _no("family_nri"), "PM-KISAN Operational Guidelines 4.1(c)"),
            ("declaration", _yes("land_record_seeded"), "PIB Release ID 2330414"),
            ("declaration", _yes("aadhaar_seeded_bank"), "PIB Release ID 2330414"),
            ("declaration", _yes("ekyc_done"), "PIB Release ID 2330414"),
        ],
    },
    {
        "code": "pm_kusum",
        "name": "PM-KUSUM - Kisan Urja Suraksha evam Utthaan Mahabhiyan",
        "authority": "Ministry of New and Renewable Energy",
        "level": Scheme.CENTRAL,
        "state": "",
        "status": Scheme.ACTIVE,
        "source_citation": (
            "PIB Release ID 2042069 (MNRE, 06 Aug 2024) and PIB Release ID 2244667 "
            "(MNRE, 24 Mar 2026); revised comprehensive guidelines dated 17.01.2024"
        ),
        "source_read_on": READ_2026_12_11,
        "recheck_before": RECHECK_2027_05_31,
        "apply_url": "",
        "benefits": ["component_a", "component_b", "component_c", "cfa_30_or_50"],
        "documents": [],
        "unknowns": [
            "no_end_date",
            "maharashtra_state_share_unknown",
            "maharashtra_application_route_unknown",
            "no_per_farmer_limits_stated",
        ],
        "rules": [
            ("has_cultivable_land", {}, "PM-KUSUM Components A, B and C: land or a pump"),
            (
                "state_allocation_dependent",
                {"agency_i18n_key": "schemes.agencies.maharashtra_sia"},
                "PIB Release ID 2244667: demand-driven, beneficiary selection by the State "
                "Implementing Agency",
            ),
        ],
    },
    {
        "code": "pmfby",
        "name": "PMFBY - Pradhan Mantri Fasal Bima Yojana",
        "authority": "Ministry of Agriculture & Farmers Welfare",
        "level": Scheme.CENTRAL,
        "state": "",
        "status": Scheme.ACTIVE,
        "source_citation": (
            "PMFBY Operational Guidelines 2023 (effective Kharif 2023), Department of Agriculture "
            "& Farmers Welfare letter No. 11019/01/2022-Cr. II (Part-I) (FTS-111875), 6 Nov 2024, "
            "190 pages; premium caps cross-checked against PIB Release ID 1738233. The canonical "
            "host was unreachable, so the document was read from a copy; the source is the "
            "Department document, not the copy."
        ),
        "source_read_on": READ_2026_12_11,
        "recheck_before": RECHECK_2027_05_31,
        "apply_url": "https://pmfby.gov.in/",
        "benefits": ["yield_loss_cover", "optional_addons", "premium_caps"],
        "documents": ["aadhaar", "land_record_or_tenancy", "sowing_declaration"],
        "unknowns": [
            "maharashtra_notified_crops_unknown",
            "maharashtra_cutoff_dates_unknown",
            "sum_insured_unknown",
            "insurer_unknown",
        ],
        "rules": [
            ("has_cultivable_land", {}, "PMFBY Operational Guidelines 2023, 3.1"),
            (
                "needs_state_notification",
                {"what_i18n_key": "schemes.notifications.notified_crop_and_area"},
                "PMFBY Operational Guidelines 2023, 3.1: notified crops in notified areas",
            ),
            (
                "declaration",
                _yes("tenant_or_sharecropper_documents"),
                "PMFBY Operational Guidelines 2023, 3.1: insurable interest and land documents",
            ),
            ("declaration", _yes("aadhaar_seeded_bank"), "PMFBY Operational Guidelines 2023, 3.1"),
            (
                "premium_cap_only",
                {"cap_percent": "2.0", "season": "kharif"},
                "PMFBY Operational Guidelines 2023, 13.1 Table 1: 2.0% of sum insured or the "
                "actuarial rate, whichever is less",
            ),
        ],
    },
]


class Command(BaseCommand):
    help = "Seed the government scheme registry from the sources recorded in docs/SCHEME_SOURCES.md"

    @transaction.atomic
    def handle(self, *args, **options):
        created = updated = 0
        for spec in SCHEMES:
            code = spec["code"]
            unknown_rules = [r for r, _, _ in spec["rules"] if r not in rule_registry.REGISTRY]
            if unknown_rules:
                # Refuse the whole seed rather than write a scheme whose rules cannot run.
                raise KeyError(f"{code}: no rule registered for {unknown_rules}")

            scheme, was_created = Scheme.objects.update_or_create(
                id=uuid.uuid5(NAMESPACE, f"scheme:{code}"),
                defaults={
                    "code": code,
                    "name": spec["name"],
                    "name_i18n_key": f"schemes.names.{code}",
                    "summary_i18n_key": f"schemes.summaries.{code}",
                    "authority": spec["authority"],
                    "level": spec["level"],
                    "state": spec["state"],
                    "status": spec["status"],
                    "source_citation": spec["source_citation"],
                    "source_read_on": spec["source_read_on"],
                    "recheck_before": spec["recheck_before"],
                    "apply_route_i18n_key": f"schemes.apply.{code}",
                    "apply_url": spec["apply_url"],
                    "benefit_i18n_keys": [f"schemes.benefits.{code}.{k}" for k in spec["benefits"]],
                    "document_i18n_keys": [f"schemes.documents.{k}" for k in spec["documents"]],
                    "unknown_i18n_keys": [f"schemes.unknowns.{code}.{k}" for k in spec["unknowns"]],
                    "benefit_value_rs": spec.get("benefit_value_rs"),
                    "benefit_period_i18n_key": spec.get("benefit_period_i18n_key", ""),
                    # No scheme in the registry publishes a closing date; see each one's unknowns.
                    "deadline": spec.get("deadline"),
                    "is_demo_data": False,
                },
            )
            created += int(was_created)
            updated += int(not was_created)

            seen = []
            for order, (rule_code, params, clause) in enumerate(spec["rules"]):
                SchemeRule.objects.update_or_create(
                    id=uuid.uuid5(NAMESPACE, f"rule:{code}:{order}"),
                    defaults={
                        "scheme": scheme,
                        "rule_code": rule_code,
                        "params": params,
                        "source_clause": clause,
                        "order": order,
                        "is_demo_data": False,
                    },
                )
                seen.append(uuid.uuid5(NAMESPACE, f"rule:{code}:{order}"))
            # A rule removed from this file must disappear from the database too, or a stale rule
            # keeps deciding eligibility after the source stopped supporting it.
            scheme.rules.exclude(id__in=seen).delete()

        self.stdout.write(self.style.SUCCESS(f"schemes: {created} created, {updated} updated"))
