from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.constants import RoleCode
from core.permissions import roles_required

from . import services
from .models import ResidueBatch
from .serializers import BatchSerializer, DeclareQuantitySerializer


class BatchViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):  # fmt: skip
    """Read-only plus named actions: a batch is created by an event, never by a POST."""

    serializer_class = BatchSerializer
    permission_classes = [IsAuthenticated, roles_required(RoleCode.FARMER)]

    def get_queryset(self):
        return ResidueBatch.objects.filter(farmer__user=self.request.user).select_related("unit")

    def handle_exception(self, exc):
        if isinstance(exc, services.ResidueError):
            body = {"detail": str(exc), "code": exc.code, "params": exc.params}
            return Response(body, status=status.HTTP_400_BAD_REQUEST)
        return super().handle_exception(exc)

    @extend_schema(request=None, responses=dict)
    @action(detail=True, methods=["get"])
    def trace(self, request, pk=None):
        return Response(services.trace(self.get_object()))

    @extend_schema(request=DeclareQuantitySerializer, responses=BatchSerializer)
    @action(detail=True, methods=["post"], url_path="declare-quantity")
    def declare_quantity(self, request, pk=None):
        batch = self.get_object()
        s = DeclareQuantitySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        batch = services.declare_quantity(
            batch, s.validated_data["quantity"], s.validated_data["unit"]
        )
        return Response(BatchSerializer(batch).data)
