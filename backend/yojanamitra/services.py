"""yojanamitra rules. Other modules are reached only through their `services`.

This module reads `core` (the farmer, their farms, units) and nothing else. It has no writes to any
other module and publishes no events: telling a farmer what they may be eligible for changes
nothing anywhere else in the platform.
"""

from datetime import date
from decimal import Decimal

from django.db import transaction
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


def schemes_queryset():
    return Scheme.objects.prefetch_related("rules").order_by("name")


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
        row, _ = SchemeDeclaration.objects.update_or_create(
            farmer=farmer,
            question_code=code,
            defaults={"answer": answer, "declared_at": now},
        )
        saved.append(row)
    return saved


def declarations_for(farmer: FarmerProfile) -> dict[str, SchemeDeclaration]:
    return {row.question_code: row for row in farmer.scheme_declarations.all()}
