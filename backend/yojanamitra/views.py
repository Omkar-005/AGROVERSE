"""yojanamitra API.

There is no apply endpoint and there never should be. This module tells a farmer what they may be
eligible for, which documents they need and where to go; the application itself happens on the
government's own portal, in the farmer's hands. A submit button here would let a farmer believe an
application had been made when it had not, and miss the scheme.
"""

from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.constants import RoleCode
from core.permissions import roles_required

from . import catalogue, eligibility, services
from . import serializers as sz


class SchemeViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):  # fmt: skip
    """Schemes are reference data: read-only, seeded from sources, never created over the API."""

    serializer_class = sz.SchemeSerializer
    permission_classes = [IsAuthenticated, roles_required(RoleCode.FARMER)]
    lookup_field = "code"
    lookup_value_regex = "[a-z0-9_]+"

    def get_queryset(self):
        return services.schemes_queryset()

    def handle_exception(self, exc):
        if isinstance(exc, services.SchemeError):
            body = {"detail": str(exc), "code": exc.code, "params": exc.params}
            return Response(body, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)

    @property
    def farmer(self):
        return self.request.user.farmer_profile

    @extend_schema(request=None, responses=dict)
    @action(detail=False, methods=["get"])
    def eligibility(self, request):
        """Every scheme evaluated for the signed-in farmer, grouped and ordered for the screen.

        Every scheme in the registry is returned: no top-N cap, no ranking cutoff, no opaque
        score. The ordering is the Phase 6 spec's - group, then published benefit value, then
        deadline, then name - and it is computed here so the screen cannot invent one.
        """
        pairs = services.evaluate_all(self.farmer)
        payload = [sz.evaluation_payload(s, e) for s, e in pairs]
        counts = {g: 0 for g in eligibility.GROUPS}
        for row in payload:
            counts[row["group"]] += 1
        return Response(
            {
                "schemes": payload,
                "groups": [
                    {"code": g, "i18n_key": eligibility.GROUP_I18N[g], "count": counts[g]}
                    for g in eligibility.GROUPS
                ],
                "coverage": services.coverage(),
                # "These opened since you last looked" - unread, so it survives a reload and is
                # dismissed by marking the notification read, not by a flag on this response.
                "newly_eligible": services.unread_newly_eligible(self.farmer),
            }
        )

    @extend_schema(request=None, responses=dict)
    @action(detail=False, methods=["get"])
    def catalogue(self, request):
        """Information-only entries, and which of them match facts already in the profile.

        No verdict, no rule, no score: `suggested` lists the codes whose tags match a recorded
        fact (a farm, its area), and the screen labels every card "not checked by this app".
        """
        entries = catalogue.active_entries()
        return Response(
            {
                "entries": sz.CatalogueSchemeSerializer(entries, many=True).data,
                "suggested": catalogue.suggested_codes(self.farmer),
            }
        )

    @extend_schema(request=None, responses=dict, operation_id="schemes_one_eligibility_retrieve")
    @action(detail=True, methods=["get"], url_path="eligibility")
    def scheme_eligibility(self, request, code=None):
        scheme = self.get_object()
        evaluation = services.evaluate_scheme(self.farmer, scheme)
        return Response(sz.evaluation_payload(scheme, evaluation))

    @extend_schema(request=None, responses=dict)
    @action(detail=False, methods=["get"])
    def questions(self, request):
        """The declaration catalogue with this farmer's current answers, if any."""
        given = services.declarations_for(self.farmer)
        users = services.question_users()
        payload = [
            sz.question_payload(q, given.get(q.code), users.get(q.code, ()))
            for q in services.declaration_catalogue()
        ]
        return Response({"questions": payload})

    @extend_schema(request=sz.RecordDeclarationsSerializer, responses=dict)
    @action(detail=False, methods=["post"])
    def declarations(self, request):
        """Record self-declared answers. All or nothing; one bad entry rejects the whole set."""
        s = sz.RecordDeclarationsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.record_declarations(self.farmer, s.validated_data["answers"])
        given = services.declarations_for(self.farmer)
        users = services.question_users()
        payload = [
            sz.question_payload(q, given.get(q.code), users.get(q.code, ()))
            for q in services.declaration_catalogue()
        ]
        return Response({"questions": payload})
