"""The farmer profile feeds scheme matching: every fact a rule reads moves a scheme result.

Each test here changes ONE fact and checks that at least one scheme result changes, in both
directions. Every absence check ("scheme X is not in group Y") first asserts the scheme WAS returned
at all - an empty result satisfies every absence check (CLAUDE.md, presence before absence).
"""

from decimal import Decimal

import pytest
from django.core.management import call_command

from core.models import Unit
from yojanamitra import eligibility, questions, services
from yojanamitra.models import Scheme, SchemeDeclaration
from yojanamitra.rules import FAIL, PASS, UNKNOWN

from .conftest import client_for
from .factories import FarmFactory

pytestmark = pytest.mark.django_db

CLEAR = {
    "institutional_holder": "no",
    "family_political_office": "no",
    "family_govt_employment": "none",
    "family_pension_10k": "no",
    "family_income_tax": "no",
    "family_registered_professional": "no",
    "family_nri": "no",
    "aadhaar_seeded_bank": "yes",
    "ekyc_done": "yes",
}


@pytest.fixture
def schemes(db):
    call_command("seed_schemes")
    return {s.code: s for s in Scheme.objects.all()}


def groups(farmer) -> dict[str, str]:
    """scheme code -> group, with a presence guard: a result that is empty fails loudly."""
    pairs = services.evaluate_all(farmer)
    assert len(pairs) >= 5, "no scheme results came back; every absence check below would pass"
    return {scheme.code: evaluation.group for scheme, evaluation in pairs}


def rule_outcome(farmer, scheme, question=None, rule_code=None):
    evaluation = services.evaluate_scheme(farmer, scheme)
    assert evaluation.results, "the scheme returned no rule results"
    for r in evaluation.results:
        if (question and r.needs_question == question) or (rule_code and r.rule_code == rule_code):
            return r.outcome
    raise AssertionError("the rule was not among the scheme's results")


@pytest.mark.parametrize(
    ("question", "blocking", "expected_group"),
    [
        ("institutional_holder", "yes", eligibility.GROUP_NOT_ELIGIBLE),
        ("family_political_office", "yes", eligibility.GROUP_NOT_ELIGIBLE),
        ("family_govt_employment", "other", eligibility.GROUP_NOT_ELIGIBLE),
        ("family_pension_10k", "yes", eligibility.GROUP_NOT_ELIGIBLE),
        ("family_income_tax", "yes", eligibility.GROUP_NOT_ELIGIBLE),
        ("family_registered_professional", "yes", eligibility.GROUP_NOT_ELIGIBLE),
        ("family_nri", "yes", eligibility.GROUP_NOT_ELIGIBLE),
        # A missing prerequisite is "do this first", folded into the more-information group.
        ("aadhaar_seeded_bank", "no", eligibility.GROUP_MORE_INFO_REQUIRED),
        ("ekyc_done", "no", eligibility.GROUP_MORE_INFO_REQUIRED),
    ],
)
def test_each_pm_kisan_fact_moves_the_scheme_both_ways(
    schemes, farmer_a, question, blocking, expected_group
):
    FarmFactory(owner=farmer_a)
    services.record_declarations(farmer_a, CLEAR)
    assert groups(farmer_a)["pm_kisan"] == eligibility.GROUP_POTENTIALLY_ELIGIBLE

    services.record_declarations(farmer_a, {question: blocking})
    assert groups(farmer_a)["pm_kisan"] == expected_group

    services.record_declarations(farmer_a, {question: CLEAR[question]})
    assert groups(farmer_a)["pm_kisan"] == eligibility.GROUP_POTENTIALLY_ELIGIBLE


def test_aadhaar_seeded_bank_also_moves_the_other_schemes_that_read_it(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    for code in ("smam", "mahadbt_mechanization", "pmfby"):
        assert rule_outcome(farmer_a, schemes[code], question="aadhaar_seeded_bank") == UNKNOWN
    services.record_declarations(farmer_a, {"aadhaar_seeded_bank": "yes"})
    for code in ("smam", "mahadbt_mechanization", "pmfby"):
        assert rule_outcome(farmer_a, schemes[code], question="aadhaar_seeded_bank") == PASS
    services.record_declarations(farmer_a, {"aadhaar_seeded_bank": "no"})
    for code in ("smam", "mahadbt_mechanization", "pmfby"):
        assert rule_outcome(farmer_a, schemes[code], question="aadhaar_seeded_bank") == FAIL


def test_document_questions_are_gone_and_the_portal_checks_are_noted_instead(schemes, farmer_a):
    """Farmers upload papers on the government portal, so the app asks no document questions."""
    from yojanamitra import questions

    assert {"land_record_seeded", "tenant_or_sharecropper_documents"}.isdisjoint(questions.CODES)
    assert len(questions.CODES) > 5  # presence first: the catalogue is not simply empty
    kisan, pmfby = schemes["pm_kisan"], schemes["pmfby"]
    assert "land_record_checked_by_portal" in kisan.unknown_i18n_keys[-1]
    assert "land_papers_checked_by_portal" in pmfby.unknown_i18n_keys[-1]
    for scheme in (kisan, pmfby):
        asked = {r.needs_question for r in services.evaluate_scheme(farmer_a, scheme).results}
        assert not {"land_record_seeded", "tenant_or_sharecropper_documents"} & asked


def test_operational_area_moves_the_micro_irrigation_scheme_both_ways(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    hectare = Unit.objects.get(code="hectare")
    assert groups(farmer_a)["pmksy_pdmc"] == eligibility.GROUP_MORE_INFO_REQUIRED

    farmer_a.operational_area, farmer_a.operational_area_unit = Decimal("3.000"), hectare
    farmer_a.save()
    assert groups(farmer_a)["pmksy_pdmc"] == eligibility.GROUP_POTENTIALLY_ELIGIBLE

    farmer_a.operational_area = Decimal("8.000")
    farmer_a.save()
    assert groups(farmer_a)["pmksy_pdmc"] == eligibility.GROUP_NOT_ELIGIBLE


def test_a_farm_moves_every_scheme_that_needs_cultivable_land(schemes, farmer_a):
    before = groups(farmer_a)
    land_schemes = ("smam", "pmksy_pdmc", "pm_kisan", "pm_kusum", "pmfby")
    needs_land = [c for c in land_schemes if c in before]
    assert needs_land, "none of the land-reading schemes were returned"
    for code in needs_land:
        assert (
            rule_outcome(farmer_a, schemes[code], rule_code="has_cultivable_land") == UNKNOWN
        ), code
    FarmFactory(owner=farmer_a)
    for code in needs_land:
        assert rule_outcome(farmer_a, schemes[code], rule_code="has_cultivable_land") == PASS, code


def test_dont_know_withdraws_an_earlier_answer(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    services.record_declarations(farmer_a, CLEAR)
    assert groups(farmer_a)["pm_kisan"] == eligibility.GROUP_POTENTIALLY_ELIGIBLE

    services.record_declarations(farmer_a, {"family_income_tax": questions.DONT_KNOW})
    assert not SchemeDeclaration.objects.filter(
        farmer=farmer_a, question_code="family_income_tax"
    ).exists()
    assert groups(farmer_a)["pm_kisan"] == eligibility.GROUP_MORE_INFO_REQUIRED
    assert (
        rule_outcome(farmer_a, schemes["pm_kisan"], question="family_income_tax") == UNKNOWN
    )


def test_dont_know_on_something_never_answered_is_harmless(farmer_a):
    services.record_declarations(farmer_a, {"family_nri": questions.DONT_KNOW})
    assert not SchemeDeclaration.objects.filter(farmer=farmer_a).exists()


def test_every_question_has_a_step_and_a_scheme_that_reads_it(schemes):
    used = services.question_users()
    assert used, "no question was linked to any scheme"
    for q in questions.QUESTIONS:
        assert q.step in questions.STEPS, q.code
        assert used.get(q.code), f"{q.code} is asked but no shown scheme reads it"


def test_questions_endpoint_says_why_each_is_asked_and_which_step(schemes, farmer_a):
    response = client_for(farmer_a.user).get("/api/v1/schemes/questions/")
    assert response.status_code == 200
    rows = response.data["questions"]
    assert len(rows) == len(questions.QUESTIONS)
    by_code = {r["code"]: r for r in rows}
    assert {r["step"] for r in rows} == set(questions.STEPS)
    assert "pm_kisan" in {s["code"] for s in by_code["family_nri"]["used_by"]}
    assert {"smam", "pm_kisan"} <= {s["code"] for s in by_code["aadhaar_seeded_bank"]["used_by"]}


def test_saving_dont_know_over_the_api_clears_the_answer(schemes, farmer_a):
    c = client_for(farmer_a.user)
    assert c.post("/api/v1/schemes/declarations/", {"answers": {"family_nri": "no"}}, format="json")
    response = c.post(
        "/api/v1/schemes/declarations/", {"answers": {"family_nri": "unknown"}}, format="json"
    )
    assert response.status_code == 200, response.data
    row = next(r for r in response.data["questions"] if r["code"] == "family_nri")
    assert row["answer"] is None and row["declared_at"] is None


def test_a_nonsense_answer_is_still_refused(farmer_a):
    with pytest.raises(services.SchemeError):
        services.record_declarations(farmer_a, {"family_nri": "perhaps"})


def test_presence_guard_fails_when_the_result_is_empty(db, farmer_a):
    """Proves the guard: with no schemes seeded, `groups` must raise rather than let an absence
    check pass on nothing."""
    assert Scheme.objects.count() == 0
    with pytest.raises(AssertionError, match="no scheme results"):
        groups(farmer_a)
