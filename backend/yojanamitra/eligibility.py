"""Combining three-valued rule outcomes into one answer a farmer can act on.

The combination is deliberately pessimistic. A known disqualification decides the result on its own,
however many other rules pass; an unknown never resolves to a pass. The four summaries below are the
only things this module will ever say, and none of them is the word "eligible".

Order of precedence, strongest first:

  NOT_ELIGIBLE                    any FAIL the farmer cannot act on. Decisive: one real exclusion
                                  settles it, so there is nothing to gain by asking more questions.
  MORE_INFO_NEEDED                no such FAIL, but something is UNKNOWN. This ranks ABOVE
                                  ACTION_NEEDED on purpose: telling a farmer to go and complete
                                  e-KYC before we know whether an exclusion applies sends them to do
                                  work that may be wasted.
  ACTION_NEEDED                   everything is decided and nothing excludes them, but a
                                  prerequisite is not done yet (e-KYC, Aadhaar-seeded bank account).
  LIKELY_ELIGIBLE_SELF_DECLARED   every rule passed. Still not "eligible": PM-KISAN Operational
                                  Guidelines 4.2 let States certify on self declaration and make an
                                  incorrect declaration recoverable from the farmer with penal
                                  action, so the recovery warning travels with this result and is
                                  not optional.
"""

from dataclasses import dataclass

from . import rules
from .rules import FAIL, PASS, UNKNOWN, FarmerContext, RuleResult

NOT_ELIGIBLE = "not_eligible"
MORE_INFO_NEEDED = "more_info_needed"
ACTION_NEEDED = "action_needed"
LIKELY_ELIGIBLE_SELF_DECLARED = "likely_eligible_self_declared"

SUMMARIES = (NOT_ELIGIBLE, MORE_INFO_NEEDED, ACTION_NEEDED, LIKELY_ELIGIBLE_SELF_DECLARED)

# The screen shows three groups in this order (Phase 6 spec, DECISIONS.md). The engine keeps four
# summaries because "a prerequisite is not done" and "an answer is missing" are different things to
# say to a farmer; the screen folds both into one group, and each row still says which it is.
GROUP_POTENTIALLY_ELIGIBLE = "potentially_eligible"
GROUP_MORE_INFO_REQUIRED = "more_info_required"
GROUP_NOT_ELIGIBLE = "not_eligible"
GROUPS = (GROUP_POTENTIALLY_ELIGIBLE, GROUP_MORE_INFO_REQUIRED, GROUP_NOT_ELIGIBLE)
GROUP_ORDER = {g: i for i, g in enumerate(GROUPS)}
SUMMARY_GROUP = {
    LIKELY_ELIGIBLE_SELF_DECLARED: GROUP_POTENTIALLY_ELIGIBLE,
    MORE_INFO_NEEDED: GROUP_MORE_INFO_REQUIRED,
    ACTION_NEEDED: GROUP_MORE_INFO_REQUIRED,
    NOT_ELIGIBLE: GROUP_NOT_ELIGIBLE,
}
GROUP_I18N = {
    GROUP_POTENTIALLY_ELIGIBLE: "schemes.groups.potentially_eligible",
    GROUP_MORE_INFO_REQUIRED: "schemes.groups.more_info_required",
    GROUP_NOT_ELIGIBLE: "schemes.groups.not_eligible",
}

SUMMARY_I18N = {
    NOT_ELIGIBLE: "schemes.summary.not_eligible",
    MORE_INFO_NEEDED: "schemes.summary.more_info_needed",
    ACTION_NEEDED: "schemes.summary.action_needed",
    LIKELY_ELIGIBLE_SELF_DECLARED: "schemes.summary.likely_eligible_self_declared",
}

# Shown beside any result built even partly from the farmer's own declarations. The wording the
# frontend renders for this key must say, in plain language, that the answers are not verified and
# that money already paid can be recovered if an answer is wrong.
SELF_DECLARED_WARNING = "schemes.warning.self_declared_recovery"
# Shown whenever a result rests on an unread State notification or an unknown figure.
INCOMPLETE_SOURCE_WARNING = "schemes.warning.incomplete_source"


@dataclass(frozen=True)
class Evaluation:
    scheme_code: str
    summary: str
    summary_i18n_key: str
    group: str = GROUP_MORE_INFO_REQUIRED
    results: tuple[RuleResult, ...] = ()
    warning_i18n_keys: tuple[str, ...] = ()
    # Questions and profile fields that would move this result forward, in rule order.
    needs_questions: tuple[str, ...] = ()
    needs_profile_fields: tuple[str, ...] = ()

    @property
    def is_decided(self) -> bool:
        return self.summary in (NOT_ELIGIBLE, LIKELY_ELIGIBLE_SELF_DECLARED)


def summarise(results: list[RuleResult] | tuple[RuleResult, ...]) -> str:
    """Reduce rule outcomes to one summary. See the precedence note at the top of this module."""
    if any(r.outcome == FAIL and not r.remediable for r in results):
        return NOT_ELIGIBLE
    if any(r.outcome == UNKNOWN for r in results):
        return MORE_INFO_NEEDED
    if any(r.outcome == FAIL and r.remediable for r in results):
        return ACTION_NEEDED
    return LIKELY_ELIGIBLE_SELF_DECLARED


def _ordered_unique(values) -> tuple[str, ...]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return tuple(seen)


def evaluate_scheme(scheme, ctx: FarmerContext) -> Evaluation:
    """Run every rule of one scheme against one farmer.

    A scheme with no rules is not a scheme that passes - it is a scheme nobody has encoded yet, so
    it reports MORE_INFO_NEEDED rather than quietly congratulating the farmer.
    """
    seeded = list(scheme.rules.all())
    if not seeded:
        return Evaluation(
            scheme_code=scheme.code,
            summary=MORE_INFO_NEEDED,
            summary_i18n_key=SUMMARY_I18N[MORE_INFO_NEEDED],
            group=SUMMARY_GROUP[MORE_INFO_NEEDED],
            results=(),
            warning_i18n_keys=(INCOMPLETE_SOURCE_WARNING,),
        )

    results = [rules.evaluate(row.rule_code, ctx, _params(row)) for row in seeded]
    summary = summarise(results)

    warnings: list[str] = []
    if any(r.self_declared for r in results) and summary != NOT_ELIGIBLE:
        warnings.append(SELF_DECLARED_WARNING)
    if summary == LIKELY_ELIGIBLE_SELF_DECLARED and SELF_DECLARED_WARNING not in warnings:
        # Belt and braces: this summary never appears without the warning, even in the odd case
        # where no rule happened to be flagged self-declared.
        warnings.append(SELF_DECLARED_WARNING)
    if scheme.unknown_i18n_keys:
        warnings.append(INCOMPLETE_SOURCE_WARNING)

    return Evaluation(
        scheme_code=scheme.code,
        summary=summary,
        summary_i18n_key=SUMMARY_I18N[summary],
        group=SUMMARY_GROUP[summary],
        results=tuple(results),
        warning_i18n_keys=tuple(warnings),
        needs_questions=_ordered_unique(r.needs_question for r in results if r.outcome != PASS),
        needs_profile_fields=_ordered_unique(
            r.needs_profile_field for r in results if r.outcome != PASS
        ),
    )


def _params(row) -> dict:
    params = dict(row.params or {})
    params.setdefault("source_clause", row.source_clause)
    return params
