"""The self-declaration questions a farmer answers so scheme rules can be decided.

Why these live here and not on `core.FarmerProfile`: they are scheme-specific declarations with a
date attached, not stable profile facts. A pension or a government job can start next year, so each
answer is stored with the moment it was given and can go stale.

FAMILY SCOPE IS NOT COSMETIC. PM-KISAN operational guidelines 4.1(b) exclude a farmer *family* in
which ONE OR MORE MEMBERS falls in a category, and section 3 defines that family as husband, wife
and minor children. A question that asks only about the person answering gets a truthful "no" from a
farmer whose spouse pays income tax, and that produces a wrong PASS. Every question whose rule comes
from 4.1(b) or 4.1(c) carries `family_scoped=True`, and `tests/test_yojanamitra.py` asserts that the
translation of each such question in every language names the family.
"""

from dataclasses import dataclass, field

YES = "yes"
NO = "no"
YES_NO = (YES, NO)

# Government employment is not a yes/no: Multi Tasking Staff, Class IV and Group D employees are
# excepted by 4.1(b)(iii) and (iv), so collapsing them into "yes" would wrongly disqualify them.
EMPLOYMENT_NONE = "none"
EMPLOYMENT_GROUP_D_MTS = "group_d_mts"
EMPLOYMENT_OTHER = "other"
EMPLOYMENT_ANSWERS = (EMPLOYMENT_NONE, EMPLOYMENT_GROUP_D_MTS, EMPLOYMENT_OTHER)

# "I don't know" is accepted by the API but never stored: it deletes any earlier answer, so the rule
# goes back to UNKNOWN. A stored non-answer would just be a second way of saying "unanswered".
DONT_KNOW = "unknown"

# The profile screen asks the questions in three short steps.
STEP_LAND = "land"
STEP_FAMILY = "family"
STEP_PAPERS = "papers"
STEPS = (STEP_LAND, STEP_FAMILY, STEP_PAPERS)


@dataclass(frozen=True)
class Question:
    """One self-declaration.

    `i18n_key` resolves under `schemes.questions.` on the frontend. `source_clause` is the clause of
    the issuing document the question exists to answer, so a reviewer can check the wording against
    the source rather than against our paraphrase.
    """

    code: str
    i18n_key: str
    answers: tuple[str, ...]
    source_clause: str
    family_scoped: bool = False
    help_i18n_key: str = ""
    step: str = STEP_FAMILY
    tags: tuple[str, ...] = field(default_factory=tuple)

    def allows(self, answer: str) -> bool:
        return answer == DONT_KNOW or answer in self.answers


QUESTIONS: tuple[Question, ...] = (
    Question(
        code="institutional_holder",
        i18n_key="schemes.questions.institutional_holder",
        step=STEP_LAND,
        answers=YES_NO,
        source_clause="PM-KISAN Operational Guidelines 4.1(a)",
        family_scoped=False,
        help_i18n_key="schemes.questions.institutional_holder_help",
        tags=("pm_kisan",),
    ),
    Question(
        code="family_political_office",
        i18n_key="schemes.questions.family_political_office",
        answers=YES_NO,
        source_clause="PM-KISAN Operational Guidelines 4.1(b)(i)-(ii)",
        family_scoped=True,
        help_i18n_key="schemes.questions.family_political_office_help",
        tags=("pm_kisan",),
    ),
    Question(
        code="family_govt_employment",
        i18n_key="schemes.questions.family_govt_employment",
        answers=EMPLOYMENT_ANSWERS,
        source_clause="PM-KISAN Operational Guidelines 4.1(b)(iii)",
        family_scoped=True,
        help_i18n_key="schemes.questions.family_govt_employment_help",
        tags=("pm_kisan",),
    ),
    Question(
        code="family_pension_10k",
        i18n_key="schemes.questions.family_pension_10k",
        answers=YES_NO,
        source_clause="PM-KISAN Operational Guidelines 4.1(b)(iv)",
        family_scoped=True,
        help_i18n_key="schemes.questions.family_pension_10k_help",
        tags=("pm_kisan",),
    ),
    Question(
        code="family_income_tax",
        i18n_key="schemes.questions.family_income_tax",
        answers=YES_NO,
        source_clause="PM-KISAN Operational Guidelines 4.1(b)(v)",
        family_scoped=True,
        help_i18n_key="schemes.questions.family_income_tax_help",
        tags=("pm_kisan",),
    ),
    Question(
        code="family_registered_professional",
        i18n_key="schemes.questions.family_registered_professional",
        answers=YES_NO,
        source_clause="PM-KISAN Operational Guidelines 4.1(b)(vi)",
        family_scoped=True,
        help_i18n_key="schemes.questions.family_registered_professional_help",
        tags=("pm_kisan",),
    ),
    Question(
        code="family_nri",
        i18n_key="schemes.questions.family_nri",
        answers=YES_NO,
        source_clause="PM-KISAN Operational Guidelines 4.1(c)",
        family_scoped=True,
        help_i18n_key="schemes.questions.family_nri_help",
        tags=("pm_kisan",),
    ),
    Question(
        code="land_record_seeded",
        i18n_key="schemes.questions.land_record_seeded",
        step=STEP_LAND,
        answers=YES_NO,
        source_clause="PM-KISAN: PIB Release ID 2330414",
        family_scoped=False,
        help_i18n_key="schemes.questions.land_record_seeded_help",
        tags=("pm_kisan",),
    ),
    Question(
        code="aadhaar_seeded_bank",
        i18n_key="schemes.questions.aadhaar_seeded_bank",
        step=STEP_PAPERS,
        answers=YES_NO,
        source_clause="PM-KISAN: PIB Release ID 2330414",
        family_scoped=False,
        help_i18n_key="schemes.questions.aadhaar_seeded_bank_help",
        tags=("pm_kisan", "smam", "pmfby"),
    ),
    Question(
        code="ekyc_done",
        i18n_key="schemes.questions.ekyc_done",
        step=STEP_PAPERS,
        answers=YES_NO,
        source_clause="PM-KISAN: PIB Release ID 2330414",
        family_scoped=False,
        help_i18n_key="schemes.questions.ekyc_done_help",
        tags=("pm_kisan",),
    ),
    Question(
        code="tenant_or_sharecropper_documents",
        i18n_key="schemes.questions.tenant_or_sharecropper_documents",
        step=STEP_LAND,
        answers=YES_NO,
        source_clause="PMFBY Operational Guidelines 2023, 3.1",
        family_scoped=False,
        help_i18n_key="schemes.questions.tenant_or_sharecropper_documents_help",
        tags=("pmfby",),
    ),
)

BY_CODE: dict[str, Question] = {q.code: q for q in QUESTIONS}
CODES: tuple[str, ...] = tuple(q.code for q in QUESTIONS)


def get(code: str) -> Question | None:
    return BY_CODE.get(code)


def for_tag(tag: str) -> tuple[Question, ...]:
    return tuple(q for q in QUESTIONS if tag in q.tags)
