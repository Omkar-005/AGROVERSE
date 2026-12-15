"""yojanamitra: the three-valued eligibility engine and the declaration catalogue.

The tests that matter most here are not the happy paths. They are:
  - that an unknown never becomes a pass,
  - that a known exclusion wins over any number of unknowns,
  - that the Group D / MTS exception in PM-KISAN 4.1(b)(iii) is honoured,
  - that owned area never decides a size test defined on the operational holding,
  - that no rupee premium figure is ever produced for PMFBY,
  - and that there is no endpoint that could look like applying on the farmer's behalf.
"""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.urls import get_resolver
from django.utils import timezone

from core.models import Unit
from yojanamitra import eligibility, questions, services
from yojanamitra.models import Scheme, SchemeDeclaration
from yojanamitra.rules import FAIL, PASS, UNKNOWN, FarmerContext, RuleResult

from .conftest import client_for
from .factories import FarmFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def schemes(db):
    call_command("seed_schemes")
    return {s.code: s for s in Scheme.objects.all()}


def answer_all(farmer, **overrides):
    """Answer every PM-KISAN question in the way that clears every exclusion."""
    answers = {
        "institutional_holder": "no",
        "family_political_office": "no",
        "family_govt_employment": "none",
        "family_pension_10k": "no",
        "family_income_tax": "no",
        "family_registered_professional": "no",
        "family_nri": "no",
        "land_record_seeded": "yes",
        "aadhaar_seeded_bank": "yes",
        "ekyc_done": "yes",
    }
    answers.update(overrides)
    services.record_declarations(farmer, answers)
    return answers


def result(outcome, remediable=False, self_declared=False):
    return RuleResult(
        rule_code="x",
        outcome=outcome,
        message_i18n_key="k",
        remediable=remediable,
        self_declared=self_declared,
    )


# --------------------------------------------------------------------------------------------
# Registry integrity: a seeded rule with no code behind it, or a question no rule reads, is a bug
# --------------------------------------------------------------------------------------------


def test_seed_creates_schemes_with_rules(schemes):
    # Presence before absence: the later integrity tests are vacuous on an empty registry.
    assert len(schemes) >= 6, schemes.keys()
    assert all(s.rules.exists() for s in schemes.values())


def test_every_seeded_rule_has_an_implementation(schemes):
    from yojanamitra import rules as registry

    seeded = {row.rule_code for s in schemes.values() for row in s.rules.all()}
    assert seeded, "no rules seeded - this test would pass on an empty database"
    assert seeded <= set(registry.REGISTRY), seeded - set(registry.REGISTRY)


def test_every_declaration_rule_names_a_real_question(schemes):
    declaration_rows = [
        row for s in schemes.values() for row in s.rules.all() if row.rule_code == "declaration"
    ]
    assert declaration_rows, "no declaration rules seeded"
    for row in declaration_rows:
        assert questions.get(row.params["question"]) is not None, row.params


def test_every_question_is_used_by_some_rule(schemes):
    used = {
        row.params.get("question")
        for s in schemes.values()
        for row in s.rules.all()
        if row.rule_code == "declaration"
    }
    assert used, "no declaration rules seeded"
    orphans = set(questions.CODES) - used
    assert not orphans, f"questions asked but never read by a rule: {orphans}"


def test_every_rule_carries_a_source_clause(schemes):
    rows = [row for s in schemes.values() for row in s.rules.all()]
    assert rows
    assert all(row.source_clause.strip() for row in rows)


def test_every_scheme_records_what_it_was_read_from(schemes):
    for scheme in schemes.values():
        assert scheme.source_citation.strip()
        assert scheme.source_read_on is not None


# --------------------------------------------------------------------------------------------
# Three-valued combination
# --------------------------------------------------------------------------------------------


def test_all_pass_is_likely_eligible_never_eligible():
    assert eligibility.summarise([result(PASS), result(PASS)]) == (
        eligibility.LIKELY_ELIGIBLE_SELF_DECLARED
    )


def test_an_unknown_never_becomes_a_pass():
    assert eligibility.summarise([result(PASS), result(UNKNOWN)]) == (eligibility.MORE_INFO_NEEDED)


def test_a_hard_fail_beats_any_number_of_unknowns():
    outcomes = [result(UNKNOWN), result(UNKNOWN), result(FAIL), result(PASS)]
    assert eligibility.summarise(outcomes) == eligibility.NOT_ELIGIBLE


def test_a_remediable_fail_alone_is_action_needed():
    outcomes = [result(PASS), result(FAIL, remediable=True)]
    assert eligibility.summarise(outcomes) == eligibility.ACTION_NEEDED


def test_more_info_outranks_action_needed():
    """Do not send a farmer to complete e-KYC before we know an exclusion does not apply."""
    outcomes = [result(UNKNOWN), result(FAIL, remediable=True)]
    assert eligibility.summarise(outcomes) == eligibility.MORE_INFO_NEEDED


def test_a_scheme_with_no_rules_does_not_pass(db):
    empty = Scheme.objects.create(
        code="empty_scheme",
        name="Encoded by nobody",
        name_i18n_key="schemes.names.empty_scheme",
        summary_i18n_key="schemes.summaries.empty_scheme",
        authority="n/a",
        level=Scheme.CENTRAL,
        source_citation="none",
        source_read_on=timezone.now().date(),
    )
    ctx = FarmerContext(farmer_id="x")
    evaluation = eligibility.evaluate_scheme(empty, ctx)
    assert evaluation.summary == eligibility.MORE_INFO_NEEDED


def test_likely_eligible_always_carries_the_recovery_warning(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a)
    evaluation = services.evaluate_scheme(farmer_a, schemes["pm_kisan"])
    assert evaluation.summary == eligibility.LIKELY_ELIGIBLE_SELF_DECLARED
    assert eligibility.SELF_DECLARED_WARNING in evaluation.warning_i18n_keys


# --------------------------------------------------------------------------------------------
# PM-KISAN exclusions
# --------------------------------------------------------------------------------------------


def test_income_tax_in_the_family_excludes(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a, family_income_tax="yes")
    evaluation = services.evaluate_scheme(farmer_a, schemes["pm_kisan"])
    assert evaluation.summary == eligibility.NOT_ELIGIBLE


def test_group_d_employment_is_excepted_not_excluded(schemes, farmer_a):
    """4.1(b)(iii) excepts Multi Tasking Staff, Class IV and Group D. Collapsing the answer to a
    yes/no would wrongly disqualify exactly the poorest government-employed families."""
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a, family_govt_employment="group_d_mts")
    evaluation = services.evaluate_scheme(farmer_a, schemes["pm_kisan"])
    assert evaluation.summary == eligibility.LIKELY_ELIGIBLE_SELF_DECLARED

    answer_all(farmer_a, family_govt_employment="other")
    evaluation = services.evaluate_scheme(farmer_a, schemes["pm_kisan"])
    assert evaluation.summary == eligibility.NOT_ELIGIBLE


def test_unanswered_questions_leave_the_result_undecided(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    services.record_declarations(farmer_a, {"family_income_tax": "no"})
    evaluation = services.evaluate_scheme(farmer_a, schemes["pm_kisan"])
    assert evaluation.summary == eligibility.MORE_INFO_NEEDED
    assert "family_nri" in evaluation.needs_questions


def test_missing_ekyc_is_an_action_not_a_rejection(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a, ekyc_done="no")
    evaluation = services.evaluate_scheme(farmer_a, schemes["pm_kisan"])
    assert evaluation.summary == eligibility.ACTION_NEEDED
    failing = [r for r in evaluation.results if r.outcome == FAIL]
    assert failing and all(r.remediable for r in failing)


def test_pm_kisan_applies_no_land_size_limit(schemes, farmer_a):
    """Limited to 2 ha at launch, extended to all holdings with effect from 1.6.2019 (FAQ 2)."""
    hectare = Unit.objects.get(code="hectare")
    farmer_a.operational_area = Decimal("40.000")
    farmer_a.operational_area_unit = hectare
    farmer_a.save()
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a)
    evaluation = services.evaluate_scheme(farmer_a, schemes["pm_kisan"])
    assert evaluation.summary == eligibility.LIKELY_ELIGIBLE_SELF_DECLARED


def test_declarations_are_stamped_with_when_they_were_given(farmer_a):
    before = timezone.now() - timedelta(seconds=1)
    services.record_declarations(farmer_a, {"family_income_tax": "no"})
    row = SchemeDeclaration.objects.get(farmer=farmer_a, question_code="family_income_tax")
    assert row.declared_at > before


# --------------------------------------------------------------------------------------------
# Operational holding vs owned area
# --------------------------------------------------------------------------------------------


def _ctx(owned=None, operational=None):
    return FarmerContext(
        farmer_id="x",
        owned_area_ha=Decimal(owned) if owned is not None else None,
        operational_area_ha=Decimal(operational) if operational is not None else None,
        farm_count=1,
    )


@pytest.mark.parametrize("owned", ["0.5", "4.9", "12.0"])
def test_owned_area_alone_never_decides_a_size_test(owned):
    """Operational holding = owned + leased in - leased out. Owned area is the wrong quantity in
    BOTH directions: leasing out can put a large owner below a threshold, leasing in can put a
    small owner above it. So owned-only is UNKNOWN, never a pass and never a fail."""
    from yojanamitra import rules

    outcome = rules.evaluate("operational_area_below", _ctx(owned=owned), {"threshold_ha": "5.0"})
    assert outcome.outcome == UNKNOWN
    assert outcome.needs_profile_field == "operational_area"


def test_operational_area_decides_the_size_test_both_ways():
    from yojanamitra import rules

    below = rules.evaluate(
        "operational_area_below", _ctx(operational="4.999"), {"threshold_ha": "5.0"}
    )
    above = rules.evaluate(
        "operational_area_below", _ctx(operational="5.000"), {"threshold_ha": "5.0"}
    )
    assert below.outcome == PASS
    assert above.outcome == FAIL


def test_area_converts_from_acres_to_hectares(farmer_a):
    acre = Unit.objects.get(code="acre")
    farmer_a.operational_area = Decimal("10.000")  # 10 acres = 4.0469 ha
    farmer_a.operational_area_unit = acre
    farmer_a.save()
    ctx = services.build_context(farmer_a)
    assert Decimal("4.04") < ctx.operational_area_ha < Decimal("4.05")


# --------------------------------------------------------------------------------------------
# PMFBY: a premium that cannot be computed is never shown as a figure
# --------------------------------------------------------------------------------------------


def test_pmfby_never_produces_a_rupee_premium(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a)
    services.record_declarations(farmer_a, {"tenant_or_sharecropper_documents": "yes"})
    evaluation = services.evaluate_scheme(farmer_a, schemes["pmfby"])

    premium = [r for r in evaluation.results if r.rule_code == "premium_cap_only"]
    # Presence before absence: without this the "no rupee figure" check passes on an empty list.
    assert len(premium) == 1, evaluation.results
    only = premium[0]
    assert only.outcome == UNKNOWN
    assert only.params["cap_percent"] == "2.0"
    rendered = " ".join(str(v) for v in only.params.values())
    assert "₹" not in rendered and "Rs" not in rendered


def test_pmfby_stays_undecided_without_the_state_notification(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a)
    services.record_declarations(farmer_a, {"tenant_or_sharecropper_documents": "yes"})
    evaluation = services.evaluate_scheme(farmer_a, schemes["pmfby"])
    assert evaluation.summary == eligibility.MORE_INFO_NEEDED


def test_pm_kusum_is_never_more_than_may_apply(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    evaluation = services.evaluate_scheme(farmer_a, schemes["pm_kusum"])
    assert evaluation.summary == eligibility.MORE_INFO_NEEDED


# --------------------------------------------------------------------------------------------
# Declarations: validation and all-or-nothing
# --------------------------------------------------------------------------------------------


def test_an_unknown_question_rejects_the_whole_set(farmer_a):
    with pytest.raises(services.SchemeError):
        services.record_declarations(farmer_a, {"family_income_tax": "no", "not_a_question": "no"})
    assert not SchemeDeclaration.objects.filter(farmer=farmer_a).exists()


def test_an_answer_outside_the_catalogue_rejects_the_whole_set(farmer_a):
    with pytest.raises(services.SchemeError):
        services.record_declarations(
            farmer_a, {"family_income_tax": "no", "family_govt_employment": "maybe"}
        )
    assert not SchemeDeclaration.objects.filter(farmer=farmer_a).exists()


def test_answering_again_replaces_the_previous_answer(farmer_a):
    services.record_declarations(farmer_a, {"family_income_tax": "no"})
    services.record_declarations(farmer_a, {"family_income_tax": "yes"})
    rows = SchemeDeclaration.objects.filter(farmer=farmer_a, question_code="family_income_tax")
    assert rows.count() == 1
    assert rows.first().answer == "yes"


# --------------------------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------------------------


def test_farmer_sees_schemes_and_their_eligibility(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a)
    c = client_for(farmer_a.user)

    listing = c.get("/api/v1/schemes/")
    assert listing.status_code == 200
    codes = {row["code"] for row in listing.data["results"]}
    assert {"pm_kisan", "smam", "pmksy_pdmc", "pm_kusum", "pmfby"} <= codes  # presence first
    assert "mahadbt_mechanization" not in codes  # status unknown: hidden until verified

    overview = c.get("/api/v1/schemes/eligibility/")
    assert overview.status_code == 200
    by_code = {row["scheme"]["code"]: row for row in overview.data["schemes"]}
    assert by_code["pm_kisan"]["summary"] == eligibility.LIKELY_ELIGIBLE_SELF_DECLARED
    assert eligibility.SELF_DECLARED_WARNING in by_code["pm_kisan"]["warning_i18n_keys"]


def test_single_scheme_eligibility_endpoint(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    c = client_for(farmer_a.user)
    response = c.get("/api/v1/schemes/pm_kisan/eligibility/")
    assert response.status_code == 200
    assert response.data["summary"] == eligibility.MORE_INFO_NEEDED
    assert response.data["results"], "no rule results returned"


def test_questions_endpoint_returns_the_catalogue_with_this_farmers_answers(schemes, farmer_a):
    services.record_declarations(farmer_a, {"family_income_tax": "no"})
    c = client_for(farmer_a.user)
    response = c.get("/api/v1/schemes/questions/")
    assert response.status_code == 200
    by_code = {q["code"]: q for q in response.data["questions"]}
    assert len(by_code) == len(questions.CODES)
    assert by_code["family_income_tax"]["answer"] == "no"
    assert by_code["family_nri"]["answer"] is None


def test_declarations_endpoint_saves_and_returns_the_catalogue(schemes, farmer_a):
    c = client_for(farmer_a.user)
    response = c.post(
        "/api/v1/schemes/declarations/",
        {"answers": {"family_income_tax": "no"}},
        format="json",
    )
    assert response.status_code == 200
    by_code = {q["code"]: q for q in response.data["questions"]}
    assert by_code["family_income_tax"]["answer"] == "no"


def test_a_bad_answer_returns_400_and_saves_nothing(schemes, farmer_a):
    c = client_for(farmer_a.user)
    response = c.post(
        "/api/v1/schemes/declarations/",
        {"answers": {"family_govt_employment": "maybe"}},
        format="json",
    )
    assert response.status_code == 400
    assert response.data["code"] == "invalid_answer"
    assert not SchemeDeclaration.objects.filter(farmer=farmer_a).exists()


def test_one_farmers_declarations_are_not_another_farmers(schemes, farmer_a, farmer_b):
    services.record_declarations(farmer_a, {"family_income_tax": "yes"})
    c = client_for(farmer_b.user)
    response = c.get("/api/v1/schemes/questions/")
    by_code = {q["code"]: q for q in response.data["questions"]}
    assert by_code["family_income_tax"]["answer"] is None


def test_a_non_farmer_cannot_read_scheme_eligibility(schemes, db):
    buyer = UserFactory(role_code="agri_buyer")
    c = client_for(buyer)
    assert c.get("/api/v1/schemes/eligibility/").status_code == 403


def test_anonymous_is_refused(schemes, client):
    assert client.get("/api/v1/schemes/").status_code in (401, 403)


def test_there_is_no_apply_endpoint():
    """yojanamitra tells a farmer where to apply; it never submits an application.

    Presence before absence: assert the module's own routes exist first, or this check would pass
    on a day when the whole URL tree failed to load.
    """
    all_routes: list[str] = []

    def walk(resolver, prefix=""):
        for entry in resolver.url_patterns:
            path = prefix + str(entry.pattern)
            if hasattr(entry, "url_patterns"):
                walk(entry, path)
            else:
                all_routes.append(path)

    walk(get_resolver())
    scheme_paths = [r for r in all_routes if "schemes/" in r]
    assert len(scheme_paths) >= 4, all_routes
    assert not [r for r in scheme_paths if "apply" in r], scheme_paths


# --------------------------------------------------------------------------------------------
# The Phase 6 display contract: three groups, ordered, counted, with a numeric gap and coverage
# --------------------------------------------------------------------------------------------


def test_every_scheme_appears_exactly_once_with_a_group(schemes, farmer_a):
    """No top-N cap, no ranking cutoff: every scheme in the registry is shown."""
    FarmFactory(owner=farmer_a)
    c = client_for(farmer_a.user)
    data = c.get("/api/v1/schemes/eligibility/").data
    codes = [row["scheme"]["code"] for row in data["schemes"]]
    shown = sorted(c for c in schemes if c != "mahadbt_mechanization")  # unknown status: hidden
    assert len(codes) >= 5
    assert sorted(codes) == shown
    assert len(codes) == len(set(codes))
    assert all(row["group"] in eligibility.GROUPS for row in data["schemes"])


def test_the_three_groups_come_back_in_the_specified_order_with_counts(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a, family_income_tax="yes")
    c = client_for(farmer_a.user)
    data = c.get("/api/v1/schemes/eligibility/").data

    assert [g["code"] for g in data["groups"]] == list(eligibility.GROUPS)
    counts = {g["code"]: g["count"] for g in data["groups"]}
    assert sum(counts.values()) == len(data["schemes"])
    # The income-tax answer disqualifies PM-KISAN, so that group is not empty.
    assert counts[eligibility.GROUP_NOT_ELIGIBLE] >= 1
    by_code = {row["scheme"]["code"]: row for row in data["schemes"]}
    assert by_code["pm_kisan"]["group"] == eligibility.GROUP_NOT_ELIGIBLE


def test_schemes_arrive_grouped_then_by_benefit_value(schemes, farmer_a):
    """Group order first; inside a group, a published amount sorts above one with none."""
    FarmFactory(owner=farmer_a)
    c = client_for(farmer_a.user)
    rows = c.get("/api/v1/schemes/eligibility/").data["schemes"]

    positions = [eligibility.GROUP_ORDER[r["group"]] for r in rows]
    assert positions == sorted(positions), "groups are not contiguous and in order"

    for group in eligibility.GROUPS:
        inside = [r for r in rows if r["group"] == group]
        valued = [i for i, r in enumerate(inside) if r["scheme"]["benefit_value_rs"] is not None]
        unvalued = [i for i, r in enumerate(inside) if r["scheme"]["benefit_value_rs"] is None]
        if valued and unvalued:
            assert max(valued) < min(unvalued), f"{group}: a scheme with no value sorted first"


def test_a_failed_size_rule_carries_the_numeric_gap(db):
    """ "You do not qualify" is not enough: the screen must be able to say by how much."""
    from yojanamitra import rules

    outcome = rules.evaluate(
        "operational_area_below", _ctx(operational="2.400"), {"threshold_ha": "2.0"}
    )
    assert outcome.outcome == FAIL
    assert outcome.gap == {
        "value": "2.400",
        "limit": "2.0",
        "unit_i18n_key": "units.hectare",
        "label_i18n_key": "schemes.gapLabels.operational_area",
    }


def test_a_passing_size_rule_has_no_gap(db):
    from yojanamitra import rules

    outcome = rules.evaluate(
        "operational_area_below", _ctx(operational="1.000"), {"threshold_ha": "2.0"}
    )
    assert outcome.outcome == PASS
    assert outcome.gap is None


def test_coverage_counts_what_is_seeded_and_dates_it_from_the_sources(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    c = client_for(farmer_a.user)
    coverage = c.get("/api/v1/schemes/eligibility/").data["coverage"]

    assert coverage["count"] == len(schemes) - 1  # the unknown-status scheme is not counted
    assert coverage["count"] >= 5
    visible = [s for s in schemes.values() if s.code != "mahadbt_mechanization"]
    assert coverage["central_count"] == sum(1 for s in visible if s.level == "central")
    # The only state-level scheme (MahaDBT) is hidden until verified.
    assert coverage["states"] == []
    # Dated from the most recent source actually read, never from today.
    assert coverage["last_updated"] == max(s.source_read_on for s in visible)
    assert coverage["last_updated"] < timezone.now().date() + timedelta(days=1)
    assert "myscheme.gov.in" in coverage["directory_url"]


def test_a_farmer_who_answers_nothing_sees_no_scheme_in_the_eligible_group(schemes, farmer_a):
    """An empty profile must never produce an eligible result - unknown is not a pass."""
    c = client_for(farmer_a.user)
    data = c.get("/api/v1/schemes/eligibility/").data
    counts = {g["code"]: g["count"] for g in data["groups"]}
    assert counts[eligibility.GROUP_POTENTIALLY_ELIGIBLE] == 0


# --------------------------------------------------------------------------------------------
# "Tell me when an edit opens a scheme" - the last part of the binding spec
# --------------------------------------------------------------------------------------------


def test_the_first_refresh_notifies_nothing(schemes, farmer_a):
    """Everything is new on the first run; a notice saying so would be noise, not news."""
    from core.models import Notification

    FarmFactory(owner=farmer_a)
    answer_all(farmer_a)
    newly = services.refresh_eligibility(farmer_a)
    assert newly  # schemes did become eligible
    assert not Notification.objects.filter(
        user=farmer_a.user, kind=services.NEWLY_ELIGIBLE_KIND
    ).exists()


def test_an_answer_that_opens_a_scheme_notifies(schemes, farmer_a):
    from core.models import Notification

    FarmFactory(owner=farmer_a)
    # Disqualified everywhere PM-KISAN's exclusions apply, then the answer is corrected.
    answer_all(farmer_a, family_income_tax="yes")
    services.refresh_eligibility(farmer_a)
    assert (
        services.evaluate_scheme(farmer_a, schemes["pm_kisan"]).summary == eligibility.NOT_ELIGIBLE
    )

    services.record_declarations(farmer_a, {"family_income_tax": "no"})
    newly = services.refresh_eligibility(farmer_a)
    assert "pm_kisan" in newly

    note = Notification.objects.get(user=farmer_a.user, kind=services.NEWLY_ELIGIBLE_KIND)
    assert note.payload["scheme_codes"] == ["pm_kisan"]
    assert note.payload["i18n_key"] == "schemes.newlyEligible"


def test_no_notice_when_nothing_changed(schemes, farmer_a):
    from core.models import Notification

    FarmFactory(owner=farmer_a)
    answer_all(farmer_a)
    services.refresh_eligibility(farmer_a)
    services.refresh_eligibility(farmer_a)
    services.refresh_eligibility(farmer_a)
    assert not Notification.objects.filter(
        user=farmer_a.user, kind=services.NEWLY_ELIGIBLE_KIND
    ).exists()


def test_losing_eligibility_does_not_notify(schemes, farmer_a):
    """The notice is about doors opening. A door closing is shown on the scheme itself."""
    from core.models import Notification

    FarmFactory(owner=farmer_a)
    answer_all(farmer_a)
    services.refresh_eligibility(farmer_a)
    services.record_declarations(farmer_a, {"family_income_tax": "yes"})
    services.refresh_eligibility(farmer_a)
    assert not Notification.objects.filter(
        user=farmer_a.user, kind=services.NEWLY_ELIGIBLE_KIND
    ).exists()


def test_the_banner_shows_unread_notices_and_a_read_one_disappears(schemes, farmer_a):
    FarmFactory(owner=farmer_a)
    answer_all(farmer_a, family_income_tax="yes")
    services.refresh_eligibility(farmer_a)
    services.record_declarations(farmer_a, {"family_income_tax": "no"})
    services.refresh_eligibility(farmer_a)

    c = client_for(farmer_a.user)
    data = c.get("/api/v1/schemes/eligibility/").data
    assert len(data["newly_eligible"]) == 1
    assert "pm_kisan" in data["newly_eligible"][0]["scheme_codes"]

    notification_id = data["newly_eligible"][0]["id"]
    assert c.post(f"/api/v1/notifications/{notification_id}/mark-read/").status_code == 200
    assert c.get("/api/v1/schemes/eligibility/").data["newly_eligible"] == []


def test_a_profile_edit_is_announced_on_the_outbox_and_refreshes_eligibility(schemes, farmer_a):
    """core must not call a module, so it emits and yojanamitra listens. Both halves tested."""
    from coordination import dispatcher
    from coordination.models import CoordinationEvent
    from yojanamitra import handlers
    from yojanamitra.models import SchemeEligibilitySnapshot

    handlers.register()
    assert any(n == handlers.NAME for n, _ in dispatcher.handlers_for(handlers.EVENT))

    FarmFactory(owner=farmer_a)
    answer_all(farmer_a)
    c = client_for(farmer_a.user)
    assert (
        c.patch("/api/v1/farmers/me/", {"village": "Pimpalgaon"}, format="json").status_code == 200
    )

    event = CoordinationEvent.objects.filter(event_type=handlers.EVENT).latest("created_at")
    assert event.payload["farmer_id"] == str(farmer_a.pk)

    SchemeEligibilitySnapshot.objects.filter(farmer=farmer_a).delete()
    handlers.on_profile_updated(event)
    assert SchemeEligibilitySnapshot.objects.filter(farmer=farmer_a).exists()


def test_the_handler_survives_a_deleted_profile(schemes, db):
    """The drain runs later than the edit; by then the row may be gone."""
    from yojanamitra import handlers

    class FakeEvent:
        payload = {"farmer_id": "00000000-0000-0000-0000-000000000000"}

    handlers.on_profile_updated(FakeEvent())  # must not raise


def test_a_farmer_can_record_their_operational_area(farmer_a):
    """The size rules ask for it and the list deep-links here, so it must be editable."""
    c = client_for(farmer_a.user)
    response = c.patch(
        "/api/v1/farmers/me/",
        {"operational_area": "1.500", "operational_area_unit": "hectare"},
        format="json",
    )
    assert response.status_code == 200, response.data
    farmer_a.refresh_from_db()
    assert farmer_a.operational_area == Decimal("1.500")
    assert services.build_context(farmer_a).operational_area_ha == Decimal("1.5")


def test_an_area_without_its_unit_is_refused(farmer_a):
    c = client_for(farmer_a.user)
    response = c.patch("/api/v1/farmers/me/", {"operational_area": "1.500"}, format="json")
    assert response.status_code == 400


# --------------------------------------------------------------------------------------------
# Unverified and stale schemes never appear (DECISIONS.md)
# --------------------------------------------------------------------------------------------


def _shown_codes(farmer):
    return {scheme.code for scheme, _ in services.evaluate_all(farmer)}


def test_unknown_closed_and_stale_schemes_are_hidden_everywhere(schemes, farmer_a):
    import datetime

    from yojanamitra.models import Scheme

    FarmFactory(owner=farmer_a)
    before = _shown_codes(farmer_a)
    assert "pm_kisan" in before and len(before) >= 5  # something is shown before we hide anything
    assert "mahadbt_mechanization" not in before

    Scheme.objects.filter(code="pm_kisan").update(status=Scheme.CLOSED)
    yesterday = datetime.date.today() - datetime.timedelta(days=1)
    Scheme.objects.filter(code="smam").update(recheck_before=yesterday)
    after = _shown_codes(farmer_a)
    assert {"pmfby", "pm_kusum"} <= after  # others still shown
    assert "pm_kisan" not in after  # closed
    assert "smam" not in after  # past its recheck date

    c = client_for(farmer_a.user)
    assert c.get("/api/v1/schemes/pm_kisan/").status_code == 404
    assert c.get("/api/v1/schemes/pm_kisan/eligibility/").status_code == 404
    assert services.coverage()["count"] == len(after)
