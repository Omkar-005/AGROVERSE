"""The rule registry: three-valued eligibility conditions, each bound to a clause of a source.

Every rule returns PASS, FAIL or UNKNOWN - never a bare boolean. UNKNOWN is the default and the
honest answer whenever the profile cannot supply what the clause tests. A scheme rule that cannot
be decided must say so; it must never fall through to a pass.

A FAIL is further split by `remediable`:
  - not remediable: the farmer is excluded by a condition they cannot act on today (a family member
    pays income tax). The answer is "not eligible".
  - remediable: a prerequisite is simply not done yet (e-KYC, Aadhaar-seeded bank account). The
    answer is "do this first", which is a different sentence to a farmer and must not be rendered
    as a rejection.

`eligibility.py` combines these; nothing here knows about the summary.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from . import questions

PASS = "pass"
FAIL = "fail"
UNKNOWN = "unknown"


@dataclass(frozen=True)
class RuleResult:
    rule_code: str
    outcome: str
    message_i18n_key: str
    source_clause: str = ""
    params: dict = field(default_factory=dict)
    # Which question or profile field would turn an UNKNOWN into a real answer.
    needs_question: str = ""
    needs_profile_field: str = ""
    remediable: bool = False
    # True when the only evidence is the farmer's own declaration, which the State may later check.
    self_declared: bool = False
    declared_at: datetime | None = None
    # For a numeric FAIL: what the farmer has against what the scheme allows, so the screen can say
    # "your 2.4 ha against the scheme's 2 ha limit" instead of only "you do not qualify".
    gap: dict | None = None


@dataclass
class FarmerContext:
    """Everything a rule may look at. Rules never touch the ORM themselves.

    Keeping the context explicit means a rule cannot quietly start depending on another module's
    tables, and a test can build any situation without database fixtures.
    """

    farmer_id: str
    declarations: dict[str, tuple[str, datetime]] = field(default_factory=dict)
    # Hectares. `owned_area_ha` is what the farmer owns; `operational_area_ha` is what they actually
    # cultivate (owned + leased in - leased out), which is what the schemes test.
    owned_area_ha: Decimal | None = None
    operational_area_ha: Decimal | None = None
    farm_count: int = 0
    district: str = ""

    def answer(self, question_code: str) -> tuple[str, datetime] | None:
        return self.declarations.get(question_code)


RuleFn = Callable[[FarmerContext, dict], RuleResult]
REGISTRY: dict[str, RuleFn] = {}


def rule(code: str) -> Callable[[RuleFn], RuleFn]:
    def register(fn: RuleFn) -> RuleFn:
        REGISTRY[code] = fn
        return fn

    return register


@rule("declaration")
def declaration(ctx: FarmerContext, params: dict) -> RuleResult:
    """Decide from one self-declared answer.

    `fail_answers` disqualify, `pass_answers` satisfy, anything unanswered is UNKNOWN. Both lists
    are explicit in the seed so that an answer the clause does not mention - Group D employment
    under 4.1(b)(iii), which is excepted - cannot be swept into a FAIL by a default.
    """
    code = params["question"]
    question = questions.get(code)
    if question is None:
        return RuleResult(
            rule_code="declaration",
            outcome=UNKNOWN,
            message_i18n_key="schemes.rules.question_missing",
            params={"question": code},
        )

    fail_answers = set(params.get("fail_answers", []))
    pass_answers = set(params.get("pass_answers", []))
    remediable = bool(params.get("remediable", False))
    given = ctx.answer(code)

    if given is None:
        return RuleResult(
            rule_code="declaration",
            outcome=UNKNOWN,
            message_i18n_key=f"{question.i18n_key}_unknown",
            source_clause=question.source_clause,
            needs_question=code,
            remediable=remediable,
        )

    answer, declared_at = given
    if answer in fail_answers:
        return RuleResult(
            rule_code="declaration",
            outcome=FAIL,
            message_i18n_key=f"{question.i18n_key}_fail",
            source_clause=question.source_clause,
            needs_question=code,
            remediable=remediable,
            self_declared=True,
            declared_at=declared_at,
        )
    if answer in pass_answers:
        return RuleResult(
            rule_code="declaration",
            outcome=PASS,
            message_i18n_key=f"{question.i18n_key}_pass",
            source_clause=question.source_clause,
            needs_question=code,
            self_declared=True,
            declared_at=declared_at,
        )
    # An answer the seed did not classify is not a pass. Say so rather than guess.
    return RuleResult(
        rule_code="declaration",
        outcome=UNKNOWN,
        message_i18n_key=f"{question.i18n_key}_unknown",
        source_clause=question.source_clause,
        needs_question=code,
        remediable=remediable,
    )


@rule("has_cultivable_land")
def has_cultivable_land(ctx: FarmerContext, params: dict) -> RuleResult:
    """A farmer with no farm recorded has not told us they own no land - that is UNKNOWN."""
    if ctx.farm_count > 0:
        return RuleResult(
            rule_code="has_cultivable_land",
            outcome=PASS,
            message_i18n_key="schemes.rules.has_cultivable_land_pass",
            source_clause=params.get("source_clause", ""),
            params={"farms": ctx.farm_count},
        )
    return RuleResult(
        rule_code="has_cultivable_land",
        outcome=UNKNOWN,
        message_i18n_key="schemes.rules.has_cultivable_land_unknown",
        source_clause=params.get("source_clause", ""),
        needs_profile_field="farms",
        remediable=True,
    )


@rule("operational_area_below")
def operational_area_below(ctx: FarmerContext, params: dict) -> RuleResult:
    """Size-class tests are defined on the OPERATIONAL holding, not on owned area.

    Operational holding = owned + leased in - leased out (Agriculture Census; PIB Release ID
    2085181). Owned area alone decides nothing in either direction: a farmer owning 3 ha who leases
    most of it out may be operationally marginal, and a farmer owning 1 ha who leases land in may
    be above the threshold. So when only owned area is known this rule returns UNKNOWN and asks for
    the operational figure, rather than passing or failing on the wrong quantity.
    """
    threshold = Decimal(str(params["threshold_ha"]))
    source_clause = params.get("source_clause", "")

    if ctx.operational_area_ha is not None:
        below = ctx.operational_area_ha < threshold
        return RuleResult(
            rule_code="operational_area_below",
            outcome=PASS if below else FAIL,
            message_i18n_key=(
                "schemes.rules.operational_area_below_pass"
                if below
                else "schemes.rules.operational_area_below_fail"
            ),
            source_clause=source_clause,
            params={"threshold_ha": str(threshold), "area_ha": str(ctx.operational_area_ha)},
            gap=None
            if below
            else {
                "value": str(ctx.operational_area_ha),
                "limit": str(threshold),
                "unit_i18n_key": "units.hectare",
                "label_i18n_key": "schemes.gapLabels.operational_area",
            },
        )

    return RuleResult(
        rule_code="operational_area_below",
        outcome=UNKNOWN,
        message_i18n_key="schemes.rules.operational_area_below_unknown",
        source_clause=source_clause,
        params={
            "threshold_ha": str(threshold),
            "owned_area_ha": str(ctx.owned_area_ha) if ctx.owned_area_ha is not None else "",
        },
        needs_profile_field="operational_area",
        remediable=True,
    )


@rule("state_allocation_dependent")
def state_allocation_dependent(ctx: FarmerContext, params: dict) -> RuleResult:
    """Demand-driven schemes allocated by a State agency.

    PM-KUSUM sanctions are allocated by the State Implementing Agency against a quota, so no
    platform can tell a farmer they are eligible. The honest ceiling is "you may apply".
    """
    return RuleResult(
        rule_code="state_allocation_dependent",
        outcome=UNKNOWN,
        message_i18n_key="schemes.rules.state_allocation_dependent_unknown",
        source_clause=params.get("source_clause", ""),
        params={"agency_i18n_key": params.get("agency_i18n_key", "")},
    )


@rule("needs_state_notification")
def needs_state_notification(ctx: FarmerContext, params: dict) -> RuleResult:
    """A condition that depends on a State notification this project has not read.

    PMFBY covers notified crops in notified areas. Maharashtra's notified list for the current
    season has not been read, so the condition cannot be decided here and must not be assumed.
    """
    return RuleResult(
        rule_code="needs_state_notification",
        outcome=UNKNOWN,
        message_i18n_key="schemes.rules.needs_state_notification_unknown",
        source_clause=params.get("source_clause", ""),
        params={"what_i18n_key": params.get("what_i18n_key", "")},
    )


@rule("premium_cap_only")
def premium_cap_only(ctx: FarmerContext, params: dict) -> RuleResult:
    """PMFBY farmer premium is min(cap% x sum insured, actuarial rate x sum insured).

    The cap is published. The season's actuarial rate and the State-notified sum insured are not
    known here, so a rupee figure cannot be computed and is never shown. This rule reports the cap
    as an upper bound and stays UNKNOWN by construction.
    """
    return RuleResult(
        rule_code="premium_cap_only",
        outcome=UNKNOWN,
        message_i18n_key="schemes.rules.premium_cap_only_unknown",
        source_clause=params.get("source_clause", ""),
        params={"cap_percent": str(params["cap_percent"]), "season": params.get("season", "")},
    )


def evaluate(rule_code: str, ctx: FarmerContext, params: dict) -> RuleResult:
    fn = REGISTRY.get(rule_code)
    if fn is None:
        # A seeded rule with no implementation must be loud, not silently skipped.
        raise KeyError(f"no rule registered for {rule_code!r}")
    return fn(ctx, params)
