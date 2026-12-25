"""Serializers for yojanamitra.

Everything a farmer sees is an i18n key plus parameters, never a built English sentence: a Marathi
screen must not fall back to English because the backend baked a string. The one exception is
`Scheme.name`, which is the scheme's own registered name (PM-KISAN), carried alongside
`name_i18n_key` so the frontend can show whichever its language needs.
"""

from rest_framework import serializers

from . import questions
from .models import CatalogueScheme, Scheme


class SchemeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Scheme
        fields = [
            "id", "code", "name", "name_i18n_key", "summary_i18n_key", "authority", "level",
            "state", "status", "source_citation", "source_read_on", "recheck_before",
            "apply_route_i18n_key", "apply_url", "benefit_i18n_keys", "document_i18n_keys",
            "unknown_i18n_keys", "benefit_value_rs", "benefit_period_i18n_key", "deadline",
            "is_demo_data",
        ]  # fmt: skip
        read_only_fields = fields


class QuestionSerializer(serializers.Serializer):
    """The declaration catalogue. `family_scoped` tells the UI to render the family wording."""

    code = serializers.CharField()
    i18n_key = serializers.CharField()
    help_i18n_key = serializers.CharField()
    answers = serializers.ListField(child=serializers.CharField())
    source_clause = serializers.CharField()
    family_scoped = serializers.BooleanField()
    tags = serializers.ListField(child=serializers.CharField())
    answer = serializers.CharField(allow_null=True, required=False)
    declared_at = serializers.DateTimeField(allow_null=True, required=False)


class RecordDeclarationsSerializer(serializers.Serializer):
    """`{"answers": {"family_income_tax": "no", ...}}`. Codes and values are checked in services."""

    answers = serializers.DictField(child=serializers.CharField(), allow_empty=False)


def rule_result_payload(result) -> dict:
    return {
        "rule_code": result.rule_code,
        "outcome": result.outcome,
        "message_i18n_key": result.message_i18n_key,
        "params": result.params,
        "source_clause": result.source_clause,
        "needs_question": result.needs_question or None,
        "needs_profile_field": result.needs_profile_field or None,
        "remediable": result.remediable,
        "self_declared": result.self_declared,
        "declared_at": result.declared_at,
        "gap": result.gap,
    }


def evaluation_payload(scheme, evaluation) -> dict:
    return {
        "scheme": SchemeSerializer(scheme).data,
        "summary": evaluation.summary,
        "summary_i18n_key": evaluation.summary_i18n_key,
        "group": evaluation.group,
        "warning_i18n_keys": list(evaluation.warning_i18n_keys),
        "needs_questions": list(evaluation.needs_questions),
        "needs_profile_fields": list(evaluation.needs_profile_fields),
        "results": [rule_result_payload(r) for r in evaluation.results],
    }


def question_payload(question: "questions.Question", declaration=None, used_by=()) -> dict:
    return {
        "step": question.step,
        "used_by": [{"code": s.code, "name_i18n_key": s.name_i18n_key} for s in used_by],
        "code": question.code,
        "i18n_key": question.i18n_key,
        "help_i18n_key": question.help_i18n_key,
        "answers": list(question.answers),
        "source_clause": question.source_clause,
        "family_scoped": question.family_scoped,
        "tags": list(question.tags),
        "answer": declaration.answer if declaration else None,
        "declared_at": declaration.declared_at if declaration else None,
    }


class CatalogueSchemeSerializer(serializers.ModelSerializer):
    """Information only. There is deliberately no verdict field and no rule field here."""

    class Meta:
        model = CatalogueScheme
        fields = [
            "id", "code", "name", "department", "level", "benefit_text", "tags", "official_url",
            "source_name", "source_read_on",
        ]  # fmt: skip
        read_only_fields = fields
