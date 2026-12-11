"""yojanamitra: which government schemes a farmer may be eligible for, and why.

Three things this module will not do.

It never invents scheme data. Every `Scheme` row carries the document it was read from and the date
it was read; every rule carries the clause it came from. A fact nobody read stays absent, and the
rule that needed it answers UNKNOWN rather than guessing.

It never says "eligible". Exclusions are self-declared, and PM-KISAN Operational Guidelines 4.2
make an incorrect self-declaration recoverable from the farmer with penal action. The best this
module can honestly report is LIKELY_ELIGIBLE_SELF_DECLARED, and it says so with the recovery
warning attached.

It never applies on the farmer's behalf. There is no apply endpoint and no submission state. A
farmer who believes this app applied for them, and it did not, misses the scheme - which is the
exact harm the module exists to prevent.
"""

from django.db import models
from django.db.models import Q

from core.models import BaseModel, FarmerProfile

from . import questions


class Scheme(BaseModel):
    """One government scheme, as read from the issuing authority's own document.

    `source_citation` and `source_read_on` are not decoration: a scheme fact with no traceable
    source is the thing this project refuses to ship, and `recheck_before` records the date after
    which the fact should not be trusted without reading the source again.
    """

    CENTRAL = "central"
    STATE = "state"
    LEVELS = [(CENTRAL, "Central"), (STATE, "State")]

    ACTIVE = "active"
    CLOSED = "closed"
    STATUS_UNKNOWN = "unknown"
    STATUSES = [(ACTIVE, "Active"), (CLOSED, "Closed"), (STATUS_UNKNOWN, "Unknown")]

    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=160)
    name_i18n_key = models.CharField(max_length=120)
    summary_i18n_key = models.CharField(max_length=120)
    authority = models.CharField(max_length=160)
    level = models.CharField(max_length=10, choices=LEVELS)
    state = models.CharField(max_length=100, blank=True)

    source_citation = models.TextField()
    source_read_on = models.DateField()
    recheck_before = models.DateField(null=True, blank=True)

    status = models.CharField(max_length=10, choices=STATUSES, default=STATUS_UNKNOWN)
    # Sorting inside a group is by published benefit value, then deadline (Phase 6 spec). Both are
    # null for most schemes, because most publish a percentage subsidy or no date at all, and an
    # invented figure here would sort real schemes below a guess. Nulls sort last.
    benefit_value_rs = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    benefit_period_i18n_key = models.CharField(max_length=120, blank=True)
    deadline = models.DateField(null=True, blank=True)
    # Where to apply, in the farmer's own hands. This module never submits anything.
    apply_route_i18n_key = models.CharField(max_length=120, blank=True)
    apply_url = models.URLField(blank=True)
    # i18n keys only, so nothing here is untranslated English on a Marathi screen.
    benefit_i18n_keys = models.JSONField(default=list, blank=True)
    document_i18n_keys = models.JSONField(default=list, blank=True)
    # Facts the sources did not state. Shown to the farmer as "not known", never silently dropped.
    unknown_i18n_keys = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(level="state") | ~Q(state=""),
                name="scheme_state_level_names_its_state",
            ),
        ]

    def __str__(self) -> str:
        return self.code


class SchemeRule(BaseModel):
    """One testable condition of a scheme, bound to a named function in `rules.py`.

    The logic lives in reviewable Python, not in a rule language stored in the database. A row says
    *which* rule applies to *which* scheme with *what* parameters, and carries the clause it came
    from; `rules.REGISTRY` says what the rule actually does. A row naming a rule the registry does
    not define fails `tests/test_yojanamitra.py`, so a seed cannot introduce a rule with no code
    behind it.
    """

    scheme = models.ForeignKey(Scheme, on_delete=models.CASCADE, related_name="rules")
    rule_code = models.CharField(max_length=60)
    params = models.JSONField(default=dict, blank=True)
    source_clause = models.CharField(max_length=200)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["scheme", "order", "rule_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["scheme", "rule_code", "order"], name="schemerule_unique_per_scheme"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.scheme.code}:{self.rule_code}"


class SchemeDeclaration(BaseModel):
    """A farmer's self-declared answer to one question, with the moment it was given.

    Answers go stale - a job or a pension can start next year - so `declared_at` is part of the
    record and is surfaced with any result built from it.
    """

    farmer = models.ForeignKey(
        FarmerProfile, on_delete=models.CASCADE, related_name="scheme_declarations"
    )
    question_code = models.CharField(max_length=60)
    answer = models.CharField(max_length=20)
    declared_at = models.DateTimeField()

    class Meta:
        ordering = ["question_code"]
        constraints = [
            models.UniqueConstraint(
                fields=["farmer", "question_code"], name="schemedeclaration_one_per_question"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.question_code}={self.answer}"

    @property
    def question(self) -> "questions.Question | None":
        return questions.get(self.question_code)


class SchemeEligibilitySnapshot(BaseModel):
    """What this farmer last came out eligible for, so a change can be noticed.

    The binding Phase 6 spec asks for a notice when an edit opens new schemes. That needs a
    "before" to compare against, and it has to be stored: recomputing tells you the state now, not
    that it changed. One row per farmer, overwritten each time eligibility is refreshed.
    """

    farmer = models.OneToOneField(
        FarmerProfile, on_delete=models.CASCADE, related_name="scheme_snapshot"
    )
    eligible_codes = models.JSONField(default=list, blank=True)
    computed_at = models.DateTimeField()

    def __str__(self) -> str:
        return f"{self.farmer_id}: {len(self.eligible_codes)} eligible"
