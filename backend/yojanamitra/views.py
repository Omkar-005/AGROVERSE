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

from . import serializers as sz
from . import services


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
        """Every scheme evaluated for the signed-in farmer, context built once."""
        pairs = services.evaluate_all(self.farmer)
        return Response({"schemes": [sz.evaluation_payload(s, e) for s, e in pairs]})

    @extend_schema(request=None, responses=dict)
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
        payload = [
            sz.question_payload(q, given.get(q.code)) for q in services.declaration_catalogue()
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
        payload = [
            sz.question_payload(q, given.get(q.code)) for q in services.declaration_catalogue()
        ]
        return Response({"questions": payload})
