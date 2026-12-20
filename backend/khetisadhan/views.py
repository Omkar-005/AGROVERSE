from django.contrib.gis.geos import Point
from django.db.models import Exists, OuterRef, Q
from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from coordination.geo import within_km
from core import access
from core.constants import RoleCode
from core.idempotency import idempotent
from core.permissions import roles_required

from . import services
from .models import AvailabilityWindow, Booking, Resource, ResourceCategory
from .serializers import (
    AcknowledgeSerializer,
    BookingPaymentDeclareSerializer,
    BookingSerializer,
    CategorySerializer,
    DecisionSerializer,
    QuoteSerializer,
    ResourceSerializer,
    WindowSerializer,
)

PROVIDERS = (RoleCode.MACHINERY_PROVIDER, RoleCode.LABOUR_PROVIDER)
REQUESTERS = (RoleCode.FARMER, RoleCode.FPO)
VIEWERS = (
    RoleCode.FARMER,
    RoleCode.FPO,
    RoleCode.MACHINERY_PROVIDER,
    RoleCode.LABOUR_PROVIDER,
    RoleCode.PLATFORM_ADMIN,
)


class ServiceErrorsMixin:
    """Business-rule errors from services.py become 409 / 400 / 403 with a translatable code."""

    def handle_exception(self, exc):
        mapping = {
            services.BookingConflict: status.HTTP_409_CONFLICT,
            services.BookingRuleError: status.HTTP_400_BAD_REQUEST,
            services.BookingForbidden: status.HTTP_403_FORBIDDEN,
        }
        for cls, code in mapping.items():
            if isinstance(exc, cls):
                body = {"detail": str(exc)}
                if exc.code:
                    body.update(code=exc.code, params=exc.params)
                return Response(body, status=code)
        return super().handle_exception(exc)


class CategoryViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = CategorySerializer
    pagination_class = None
    queryset = ResourceCategory.objects.order_by("kind", "name")


def _dt(request, name):
    raw = request.query_params.get(name)
    if not raw:
        return None
    value = parse_datetime(raw.replace(" ", "+"))  # "+" in a query string arrives as a space
    if value is None or value.tzinfo is None:
        raise ValidationError({name: "Use an ISO 8601 date-time with a time zone."})
    return value


class ResourceViewSet(ServiceErrorsMixin, viewsets.ModelViewSet):
    serializer_class = ResourceSerializer
    WRITE = ("create", "update", "partial_update", "destroy")

    def get_permissions(self):
        is_window_post = self.action == "availability" and self.request.method == "POST"
        if self.action in self.WRITE or is_window_post:
            return [IsAuthenticated(), roles_required(*PROVIDERS)()]
        return [IsAuthenticated(), roles_required(*VIEWERS)()]

    def get_queryset(self):
        user = self.request.user
        qs = Resource.objects.select_related("owner", "category", "capacity_unit")
        window_post = self.action == "availability" and self.request.method == "POST"
        if self.action in self.WRITE or window_post or self.request.query_params.get("mine"):
            qs = qs.filter(owner=user)
        elif user.role_code in PROVIDERS:
            qs = qs.filter(Q(is_active=True) | Q(owner=user))
        else:
            qs = qs.filter(is_active=True)
        qs = access.confine(user, qs, "owner__is_demo_data")
        p = self.request.query_params
        if p.get("category"):
            qs = qs.filter(category__code=p["category"])
        if p.get("kind"):
            qs = qs.filter(category__kind=p["kind"])
        start, end = _dt(self.request, "free_from"), _dt(self.request, "free_to")
        if start and end:
            taken = Booking.objects.filter(
                resource=OuterRef("pk"), status=Booking.CONFIRMED, exclusive=True,
                starts_at__lt=end, ends_at__gt=start,
            )  # fmt: skip
            qs = qs.annotate(_taken=Exists(taken)).filter(_taken=False)
        if p.get("lat") and p.get("lng"):
            try:
                origin = Point(float(p["lng"]), float(p["lat"]), srid=4326)
                km = float(p.get("radius_km", 50))
            except ValueError as exc:
                raise ValidationError({"lat": "lat, lng and radius_km must be numbers."}) from exc
            return within_km(qs, "location", origin, km)
        return qs.order_by("name")

    @idempotent
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @extend_schema(
        parameters=[
            OpenApiParameter("category"),
            OpenApiParameter("kind"),
            OpenApiParameter("lat", float),
            OpenApiParameter("lng", float),
            OpenApiParameter("radius_km", float),
            OpenApiParameter("free_from"),
            OpenApiParameter("free_to"),
            OpenApiParameter("mine"),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=WindowSerializer, responses=WindowSerializer(many=True))
    @action(detail=True, methods=["get", "post"], url_path="availability")
    def availability(self, request, pk=None):
        resource = self.get_object()
        if request.method == "GET":
            return Response(WindowSerializer(resource.windows.all(), many=True).data)
        s = WindowSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        w = services.add_window(
            resource.pk, request.user, s.validated_data["starts_at"], s.validated_data["ends_at"]
        )
        return Response(WindowSerializer(w).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=QuoteSerializer, responses=dict)
    @action(detail=True, methods=["post"], url_path="quote")
    def quote(self, request, pk=None):
        """What this booking would cost, computed by the same code that will charge it."""
        resource = self.get_object()
        s = QuoteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        return Response(
            services.billing_quote(resource, d["starts_at"], d["ends_at"], d.get("quantity")) or {}
        )


class WindowViewSet(mixins.DestroyModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, roles_required(*PROVIDERS)]
    serializer_class = WindowSerializer

    def get_queryset(self):
        return AvailabilityWindow.objects.filter(resource__owner=self.request.user)


class BookingViewSet(
    ServiceErrorsMixin, mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):  # fmt: skip
    serializer_class = BookingSerializer

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated(), roles_required(*REQUESTERS)()]
        return [IsAuthenticated(), roles_required(*REQUESTERS, *PROVIDERS)()]

    def get_queryset(self):
        user = self.request.user
        qs = Booking.objects.select_related(
            "resource__owner", "resource__category", "resource__capacity_unit", "requester"
        )
        scope = self.request.query_params.get("scope")
        mine, incoming = Q(requester=user), Q(resource__owner=user)
        qs = qs.filter({"mine": mine, "incoming": incoming}.get(scope, mine | incoming))
        if self.request.query_params.get("resource"):
            qs = qs.filter(resource_id=self.request.query_params["resource"])
        if self.request.query_params.get("status"):
            qs = qs.filter(status=self.request.query_params["status"])
        return qs.order_by("-starts_at")

    @extend_schema(request=BookingSerializer, responses=BookingSerializer)
    @idempotent
    def create(self, request, *args, **kwargs):
        s = BookingSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        d = s.validated_data
        b = services.request_booking(
            request.user,
            d["resource"].pk,
            d["starts_at"],
            d["ends_at"],
            d.get("quantity"),
            d.get("note", ""),
        )
        return Response(
            BookingSerializer(b, context={"request": request}).data, status=status.HTTP_201_CREATED
        )

    def _act(self, request, fn, *args):
        booking = self.get_object()
        out = fn(booking.pk, request.user, *args)
        return Response(BookingSerializer(out, context={"request": request}).data)

    @extend_schema(request=None, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._act(request, services.approve_booking)

    @extend_schema(request=DecisionSerializer, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        s = DecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return self._act(request, services.reject_booking, s.validated_data.get("note", ""))

    @extend_schema(request=None, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._act(request, services.cancel_booking)

    @extend_schema(request=None, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def reconfirm(self, request, pk=None):
        return self._act(request, services.reconfirm_booking)

    @extend_schema(request=None, responses=BookingSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        return self._act(request, services.complete_booking)

    @extend_schema(request=BookingPaymentDeclareSerializer, responses=BookingSerializer)
    @action(detail=True, methods=["post"], url_path="payments")
    @idempotent
    def payments(self, request, pk=None):
        booking = self.get_object()
        s = BookingPaymentDeclareSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        services.declare_booking_payment(
            booking.pk, request.user, d["amount"], d["method"], d.get("upi_reference", "")
        )
        booking.refresh_from_db()
        body = BookingSerializer(booking, context={"request": request}).data
        return Response(body, status=status.HTTP_201_CREATED)

    @extend_schema(request=AcknowledgeSerializer, responses=BookingSerializer)
    @action(detail=True, methods=["post"], url_path="acknowledge-payment")
    def acknowledge_payment(self, request, pk=None):
        booking = self.get_object()
        s = AcknowledgeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.acknowledge_booking_payment(booking.pk, s.validated_data["payment"], request.user)
        booking.refresh_from_db()
        return Response(BookingSerializer(booking, context={"request": request}).data)
