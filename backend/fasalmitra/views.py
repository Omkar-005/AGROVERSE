from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.constants import RoleCode
from core.idempotency import idempotent
from core.permissions import roles_required
from khetisadhan import services as equipment

from . import services
from .models import CropPlan
from .serializers import AttachSerializer, ChangeDateSerializer, PlanSerializer

CODES = {
    services.PlanConflict: status.HTTP_409_CONFLICT,
    services.PlanRuleError: status.HTTP_400_BAD_REQUEST,
    equipment.BookingForbidden: status.HTTP_403_FORBIDDEN,
    equipment.BookingRuleError: status.HTTP_400_BAD_REQUEST,
    equipment.BookingConflict: status.HTTP_409_CONFLICT,
}


class ServiceErrorsMixin:
    def handle_exception(self, exc):
        for cls, http in CODES.items():
            if isinstance(exc, cls):
                body = {"detail": str(exc)}
                if exc.code:
                    body.update(code=exc.code, params=exc.params)
                return Response(body, status=http)
        return super().handle_exception(exc)


class PlanViewSet(ServiceErrorsMixin, viewsets.ModelViewSet):
    """Farmer-only. A plan is visible to its owner alone (404 for anyone else)."""

    serializer_class = PlanSerializer
    permission_classes = [IsAuthenticated, roles_required(RoleCode.FARMER)]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return (
            CropPlan.objects.filter(farmer__user=self.request.user)
            .prefetch_related("plan_bookings", "commitments__unit")
            .order_by("-created_at")
        )

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "creating": self.action == "create"}

    @idempotent
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        plan = serializer.save(farmer=self.request.user.farmer_profile)
        services.refresh_suggestions(plan)

    @extend_schema(request=ChangeDateSerializer, responses=PlanSerializer)
    @action(detail=True, methods=["post"], url_path="change-harvest-date")
    def change_harvest_date(self, request, pk=None):
        plan = self.get_object()
        s = ChangeDateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        plan, flagged = services.change_harvest_date(
            plan.pk,
            request.user,
            s.validated_data["harvest_date"],
            s.validated_data.get("reason", ""),
        )
        services.refresh_suggestions(plan)
        data = PlanSerializer(
            plan, context=self.get_serializer_context() | {"request": request}
        ).data
        return Response({**data, "flagged": flagged})

    @extend_schema(request=AttachSerializer, responses=PlanSerializer)
    @action(detail=True, methods=["post"], url_path="bookings")
    def attach(self, request, pk=None):
        plan = self.get_object()
        s = AttachSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.attach_booking(
            plan, request.user, s.validated_data["booking_id"], s.validated_data.get("purpose", "")
        )
        data = PlanSerializer(
            plan, context=self.get_serializer_context() | {"request": request}
        ).data
        return Response(data, status=status.HTTP_201_CREATED)
