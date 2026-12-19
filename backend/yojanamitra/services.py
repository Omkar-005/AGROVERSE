"""yojanamitra rules. Other modules are reached only through their `services`.

This module reads `core` (the farmer, their farms, units) and nothing else. It has no writes to any
other module and publishes no events: telling a farmer what they may be eligible for changes
nothing anywhere else in the platform.
"""

from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.models import FarmerProfile

from . import eligibility, questions
from .models import Scheme, SchemeDeclaration
from .rules import FarmerContext

# Area units are stored against a base of square metres (core migration 0002).
SQ_M_PER_HECTARE = Decimal("10000")


class SchemeError(Exception):
    def __init__(self, message, code=None, **params):
        super().__init__(message)
        self.code = code
        self.params = params


def area_in_hectares(value, unit) -> Decimal | None:
    """Convert a stored (value, unit) area to hectares, or None if either part is missing."""
    if value is None or unit is None:
        return None
    return (Decimal(value) * Decimal(unit.to_base)) / SQ_M_PER_HECTARE


def build_context(farmer: FarmerProfile) -> FarmerContext:
    """Collect everything the rules may look at, once, so no rule touches the ORM itself."""
    declarations = {
        row.question_code: (row.answer, row.declared_at) for row in farmer.scheme_declarations.all()
    }
    return FarmerContext(
        farmer_id=str(farmer.pk),
        declarations=declarations,
        owned_area_ha=area_in_hectares(farmer.land_area, farmer.land_area_unit),
        operational_area_ha=area_in_hectares(farmer.operational_area, farmer.operational_area_unit),
        farm_count=farmer.farms.count(),
        district=farmer.district or "",
    )


def schemes_queryset(today=None):
    """Schemes that may be shown to a farmer: verified active, and not past their recheck date.

    DECISIONS.md: "Unverified and stale schemes never appear in any group." A scheme whose status
    is unknown or closed, or whose `recheck_before` has passed, is hidden everywhere (groups,
    coverage counts, detail) until someone re-reads its source and updates the row.
    """
    today = today or date.today()
    return (
        Scheme.objects.filter(status=Scheme.ACTIVE)
        .filter(Q(recheck_before__isnull=True) | Q(recheck_before__gte=today))
        .prefetch_related("rules")
        .order_by("name")
    )


def evaluate_scheme(farmer: FarmerProfile, scheme: Scheme) -> eligibility.Evaluation:
    return eligibility.evaluate_scheme(scheme, build_context(farmer))


def _sort_key(pair: tuple[Scheme, eligibility.Evaluation]):
    """Group order first, then the Phase 6 spec's order inside a group.

    Inside a group: published benefit value descending, then deadline ascending, then name. A
    scheme with no published value or date sorts last rather than being given an invented one -
    most schemes publish a percentage subsidy, not an amount, and a guess here would push real
    figures below it.
    """
    scheme, evaluation = pair
    has_value = scheme.benefit_value_rs is not None
    has_deadline = scheme.deadline is not None
    return (
        eligibility.GROUP_ORDER[evaluation.group],
        0 if has_value else 1,
        -scheme.benefit_value_rs if has_value else 0,
        0 if has_deadline else 1,
        scheme.deadline if has_deadline else date.max,
        scheme.name,
    )


def evaluate_all(farmer: FarmerProfile) -> list[tuple[Scheme, eligibility.Evaluation]]:
    """Every seeded scheme evaluated against one farmer, in the order the screen shows them."""
    ctx = build_context(farmer)
    pairs = [(scheme, eligibility.evaluate_scheme(scheme, ctx)) for scheme in schemes_queryset()]
    return sorted(pairs, key=_sort_key)


def coverage() -> dict:
    """The coverage line under the list. Counts what is seeded; claims nothing wider.

    `last_updated` is the most recent date a source was actually read, not today, so the line
    cannot quietly age into a false claim of freshness.
    """
    rows = list(schemes_queryset())
    read_dates = [s.source_read_on for s in rows if s.source_read_on]
    states = sorted({s.state for s in rows if s.state})
    return {
        "count": len(rows),
        "central_count": sum(1 for s in rows if s.level == Scheme.CENTRAL),
        "states": states,
        "last_updated": max(read_dates) if read_dates else None,
        "directory_url": "https://www.myscheme.gov.in/",
    }


def declaration_catalogue() -> tuple[questions.Question, ...]:
    return questions.QUESTIONS


@transaction.atomic
def record_declarations(farmer: FarmerProfile, answers: dict[str, str]) -> list[SchemeDeclaration]:
    """Store self-declared answers, each stamped with the moment it was given.

    Every code and every answer is checked against the catalogue first, and one bad entry rejects
    the whole call: a half-saved set of declarations is worse than none, because the farmer would
    see a result built from answers they did not finish giving.
    """
    if not answers:
        raise SchemeError("no answers given", code="no_answers")

    validated: dict[str, str] = {}
    for code, answer in answers.items():
        question = questions.get(code)
        if question is None:
            raise SchemeError(f"unknown question {code}", code="unknown_question", question=code)
        if not question.allows(answer):
            raise SchemeError(
                f"answer {answer!r} is not allowed for {code}",
                code="invalid_answer",
                question=code,
                answer=answer,
                allowed=list(question.answers),
            )
        validated[code] = answer

    now = timezone.now()
    saved = []
    for code, answer in validated.items():
        if answer == questions.DONT_KNOW:
            # "I don't know" withdraws an earlier answer; the rule goes back to UNKNOWN.
            SchemeDeclaration.objects.filter(farmer=farmer, question_code=code).delete()
            continue
        row, _ = SchemeDeclaration.objects.update_or_create(
            farmer=farmer,
            question_code=code,
            defaults={"answer": answer, "declared_at": now},
        )
        saved.append(row)

    # Answering a question is the commonest way a scheme opens, so the comparison runs here, in
    # the same transaction as the answers it is based on.
    transaction.on_commit(lambda: refresh_eligibility(farmer))
    return saved


def question_users() -> dict[str, list[Scheme]]:
    """Which shown schemes read each question, so the screen can say why it is being asked.

    Read from the seeded rules themselves, never from a hand-kept list that could drift from them.
    """
    used: dict[str, list[Scheme]] = {}
    for scheme in schemes_queryset():
        for row in scheme.rules.all():
            code = (row.params or {}).get("question")
            if code and scheme not in used.setdefault(code, []):
                used[code].append(scheme)
    return used


def declarations_for(farmer: FarmerProfile) -> dict[str, SchemeDeclaration]:
    return {row.question_code: row for row in farmer.scheme_declarations.all()}


NEWLY_ELIGIBLE_KIND = "schemes.newly_eligible"


def refresh_eligibility(farmer: FarmerProfile) -> list[str]:
    """Recompute, compare with the stored snapshot, and notify about schemes that just opened.

    Returns the scheme codes that became eligible since the last refresh. The first refresh for a
    farmer notifies nothing: everything is new then, and a notice saying so would be noise rather
    than news.
    """
    from core import services as core_services

    from .models import SchemeEligibilitySnapshot

    eligible = sorted(
        scheme.code
        for scheme, evaluation in evaluate_all(farmer)
        if evaluation.group == eligibility.GROUP_POTENTIALLY_ELIGIBLE
    )

    snapshot = SchemeEligibilitySnapshot.objects.filter(farmer=farmer).first()
    first_time = snapshot is None
    before = set(snapshot.eligible_codes) if snapshot else set()
    newly = [code for code in eligible if code not in before]

    SchemeEligibilitySnapshot.objects.update_or_create(
        farmer=farmer,
        defaults={"eligible_codes": eligible, "computed_at": timezone.now()},
    )

    if newly and not first_time:
        names = ", ".join(newly)
        core_services.notify(
            farmer.user,
            NEWLY_ELIGIBLE_KIND,
            # Title and body are stored text with no language attached; the screen renders from
            # the payload's i18n key instead, so a Marathi phone never shows an English sentence.
            title=f"{len(newly)} more schemes",
            body=names,
            i18n_key="schemes.newlyEligible",
            scheme_codes=newly,
        )
    return newly


def unread_newly_eligible(farmer: FarmerProfile) -> list[dict]:
    """Unread "these schemes just opened" notices, for the banner on the list screen."""
    from core.models import Notification

    rows = Notification.objects.filter(
        user=farmer.user, kind=NEWLY_ELIGIBLE_KIND, read_at__isnull=True
    ).order_by("-created_at")
    return [{"id": str(n.pk), "scheme_codes": n.payload.get("scheme_codes", [])} for n in rows]
