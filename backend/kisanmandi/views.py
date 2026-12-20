from django.conf import settings
from django.core import signing
from django.db.models import Q
from django.http import FileResponse
from django.urls import reverse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core import access
from core.constants import RoleCode
from core.idempotency import idempotent
from core.models import FPO, Payment
from core.permissions import roles_required

from . import services
from .models import (
    Crop,
    Listing,
    ListingPhoto,
    Offer,
    Order,
    ProcurementRequirement,
    SaleLot,
)
from .serializers import (
    ConfirmSerializer,
    ContributeSerializer,
    CounterSerializer,
    CropSerializer,
    DispatchSerializer,
    ListingMatchSerializer,
    ListingPhotoSerializer,
    ListingSerializer,
    OfferSerializer,
    OrderCreateSerializer,
    OrderPaymentDeclareSerializer,
    OrderSerializer,
    PaymentSerializer,
    RequirementMatchSerializer,
    RequirementSerializer,
    SaleLotSerializer,
)

FARMER, FPO_ROLE, BUYER, ADMIN = (
    RoleCode.FARMER, RoleCode.FPO, RoleCode.AGRI_BUYER, RoleCode.PLATFORM_ADMIN,
)  # fmt: skip
PHOTO_SALT = "kisanmandi.photo"
_IMAGE_MAGIC = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG",)}


class ServiceErrorsMixin:
    """Business-rule errors from services.py become 409 / 400 / 403 responses."""

    def handle_exception(self, exc):
        codes = {
            services.MarketConflict: status.HTTP_409_CONFLICT,
            services.MarketRuleError: status.HTTP_400_BAD_REQUEST,
            services.MarketForbidden: status.HTTP_403_FORBIDDEN,
        }
        for cls, code in codes.items():
            if isinstance(exc, cls):
                body = {"detail": str(exc)}
                if exc.code:
                    body.update(code=exc.code, params=exc.params)
                return Response(body, status=code)
        return super().handle_exception(exc)


def _role(request) -> str:
    return request.user.role_code


class CropViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = CropSerializer
    pagination_class = None
    queryset = Crop.objects.order_by("name")


# ---- listings -------------------------------------------------------------------------------


class ListingViewSet(ServiceErrorsMixin, viewsets.ModelViewSet):
    serializer_class = ListingSerializer

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy", "publish", "close",
                           "photos"):  # fmt: skip
            return [IsAuthenticated(), roles_required(FARMER)()]
        return [IsAuthenticated(), roles_required(FARMER, FPO_ROLE, BUYER, ADMIN)()]

    def get_queryset(self):
        user = self.request.user
        qs = Listing.objects.select_related("farmer__user", "crop", "unit").prefetch_related(
            "photos"
        )
        role = user.role_code
        if role == ADMIN:
            qs = access.confine(user, qs, "farmer__user__is_demo_data")
        elif role == FARMER:
            qs = qs.filter(farmer__user=user)
        elif role == FPO_ROLE:
            qs = qs.filter(farmer_id__in=access.consented_farmer_ids(user, access.READ_SCOPES))
        elif role == BUYER:
            qs = qs.filter(status=Listing.OPEN)
        else:
            qs = qs.none()
        crop = self.request.query_params.get("crop")
        if crop:
            qs = qs.filter(crop__code=crop)
        return qs.order_by("-created_at")

    @idempotent
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(farmer=self.request.user.farmer_profile)

    def perform_update(self, serializer):
        if serializer.instance.status == Listing.CLOSED:
            raise services.MarketConflict("A closed listing cannot be edited.")
        serializer.save()

    def perform_destroy(self, instance):
        if (
            instance.order_lines.exists()
            or instance.offers.exists()
            or instance.contributions.exists()
        ):
            raise services.MarketConflict("This listing has offers or orders; close it instead.")
        instance.delete()

    @extend_schema(request=None, responses=ListingSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def publish(self, request, pk=None):
        return Response(self.get_serializer(services.publish_listing(self.get_object())).data)

    @extend_schema(request=None, responses=ListingSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def close(self, request, pk=None):
        return Response(self.get_serializer(services.close_listing(self.get_object())).data)

    @extend_schema(request=ListingPhotoSerializer, responses=ListingPhotoSerializer)
    @action(detail=True, methods=["post"], url_path="photos")
    @idempotent
    def photos(self, request, pk=None):
        listing = self.get_object()
        s = ListingPhotoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        f = s.validated_data["image"]
        head = f.read(8)
        f.seek(0)
        ctype = getattr(f, "content_type", "")
        if ctype not in _IMAGE_MAGIC or not any(head.startswith(m) for m in _IMAGE_MAGIC[ctype]):
            raise ValidationError({"image": "Only JPEG or PNG photos are accepted."})
        if f.size > settings.DOCUMENT_MAX_BYTES:
            raise ValidationError({"image": "Photo is too large."})
        if listing.photos.count() >= 6:
            raise services.MarketConflict("A listing can have at most 6 photos.")
        photo = s.save(listing=listing, original_name=f.name[:255], content_type=ctype)
        return Response(ListingPhotoSerializer(photo).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=RequirementMatchSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="matches")
    def matches(self, request, pk=None):
        listing = self.get_object()
        if _role(request) != FARMER:
            raise PermissionDenied("Only the farmer sees requirement matches.")
        rows = services.match_requirements(listing)
        return Response(
            RequirementMatchSerializer(rows, many=True, context={"request": request}).data
        )


class PhotoSignedUrlView(APIView):
    """GET /listings/{listing}/photos/{photo}/signed-url/ -> short-lived URL for the image."""

    permission_classes = [IsAuthenticated, roles_required(FARMER, FPO_ROLE, BUYER, ADMIN)]

    @extend_schema(responses={200: None})
    def get(self, request, listing_id, photo_id):
        listing = get_object_or_404(ListingViewSet.get_queryset(_Req(request)), pk=listing_id)
        photo = get_object_or_404(ListingPhoto, pk=photo_id, listing=listing)
        token = signing.dumps({"p": str(photo.id)}, salt=PHOTO_SALT)
        url = reverse("listing-photo-download") + f"?token={token}"
        return Response({"url": url, "expires_in": settings.DOCUMENT_URL_TTL_SECONDS})


class _Req:
    """Lets the view reuse ListingViewSet.get_queryset scoping without instantiating a viewset."""

    def __init__(self, request):
        self.request = request
        self.action = "retrieve"


class PhotoDownloadView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(parameters=[OpenApiParameter("token", str)], responses={200: None})
    def get(self, request):
        token = request.query_params.get("token", "")
        try:
            data = signing.loads(token, salt=PHOTO_SALT, max_age=settings.DOCUMENT_URL_TTL_SECONDS)
            photo = ListingPhoto.objects.get(pk=data["p"])
        except (signing.BadSignature, ListingPhoto.DoesNotExist, KeyError) as exc:
            raise PermissionDenied("Link is invalid or has expired.") from exc
        resp = FileResponse(photo.image.open("rb"), content_type=photo.content_type)
        resp["Cache-Control"] = "private, no-store"
        return resp


# ---- requirements ---------------------------------------------------------------------------


class RequirementViewSet(ServiceErrorsMixin, viewsets.ModelViewSet):
    serializer_class = RequirementSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        return [IsAuthenticated(), roles_required(BUYER, ADMIN)()]

    def get_queryset(self):
        qs = ProcurementRequirement.objects.select_related("crop", "unit")
        if _role(self.request) == ADMIN:
            qs = access.confine(self.request.user, qs, "buyer__is_demo_data")
            return qs.order_by("-created_at")
        return qs.filter(buyer=self.request.user).order_by("-created_at")

    @idempotent
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        if _role(self.request) != BUYER:
            raise PermissionDenied("Only agricultural buyers post requirements.")
        serializer.save(buyer=self.request.user)

    def perform_update(self, serializer):
        if serializer.instance.status != ProcurementRequirement.OPEN:
            raise services.MarketConflict("Only an open requirement can be edited.")
        serializer.save()

    @extend_schema(request=None, responses=RequirementSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def cancel(self, request, pk=None):
        req = self.get_object()
        if req.status != ProcurementRequirement.OPEN:
            raise services.MarketConflict("Only an open requirement can be cancelled.")
        req.status = ProcurementRequirement.CANCELLED
        req.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(req).data)

    @extend_schema(responses=ListingMatchSerializer(many=True))
    @action(detail=True, methods=["get"])
    def matches(self, request, pk=None):
        req = self.get_object()
        rows = services.match_listings(req)
        return Response(ListingMatchSerializer(rows, many=True, context={"request": request}).data)


# ---- offers ---------------------------------------------------------------------------------


class OfferViewSet(
    ServiceErrorsMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = OfferSerializer

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated(), roles_required(BUYER)()]
        return [IsAuthenticated(), roles_required(FARMER, BUYER, ADMIN)()]

    def get_queryset(self):
        user = self.request.user
        qs = Offer.objects.select_related(
            "listing__farmer__user", "listing__crop", "listing__unit", "buyer"
        )
        qs = qs.prefetch_related("revisions")
        role = user.role_code
        if role == ADMIN:
            qs = access.confine(
                user, qs, "buyer__is_demo_data", "listing__farmer__user__is_demo_data"
            )
        elif role == BUYER:
            qs = qs.filter(buyer=user)
        elif role == FARMER:
            qs = qs.filter(listing__farmer__user=user)
        else:
            qs = qs.none()
        listing = self.request.query_params.get("listing")
        if listing:
            qs = qs.filter(listing_id=listing)
        return qs.order_by("-created_at")

    @idempotent
    def create(self, request, *args, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        offer = services.open_offer(
            request.user, d["listing"].pk, d["quantity"], d["price_per_unit"], d.get("note", "")
        )
        return Response(self.get_serializer(offer).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=CounterSerializer, responses=OfferSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def counter(self, request, pk=None):
        offer = self.get_object()
        s = CounterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        services.counter_offer(
            offer.pk, request.user, d["quantity"], d["price_per_unit"], d.get("note", "")
        )
        return Response(self.get_serializer(self.get_queryset().get(pk=offer.pk)).data)

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def accept(self, request, pk=None):
        offer = self.get_object()
        order = services.accept_offer(offer.pk, request.user)
        return Response(OrderSerializer(order, context={"request": request}).data)

    @extend_schema(request=None, responses=OfferSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def reject(self, request, pk=None):
        offer = self.get_object()
        services.close_offer(offer.pk, request.user, "reject")
        return Response(self.get_serializer(self.get_queryset().get(pk=offer.pk)).data)

    @extend_schema(request=None, responses=OfferSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def withdraw(self, request, pk=None):
        offer = self.get_object()
        services.close_offer(offer.pk, request.user, "withdraw")
        return Response(self.get_serializer(self.get_queryset().get(pk=offer.pk)).data)


# ---- orders ---------------------------------------------------------------------------------


class OrderViewSet(
    ServiceErrorsMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = OrderSerializer

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated(), roles_required(BUYER)()]
        return [IsAuthenticated(), roles_required(FARMER, FPO_ROLE, BUYER, ADMIN)()]

    def get_queryset(self):
        user = self.request.user
        qs = Order.objects.select_related("buyer", "sale_lot__fpo", "delivery").prefetch_related(
            "lines__listing__crop", "lines__listing__farmer__user", "lines__unit", "events__actor",
            "payable__payments",
        )  # fmt: skip
        role = user.role_code
        if role == ADMIN:
            qs = access.confine(
                user,
                qs,
                "buyer__is_demo_data",
                "lines__listing__farmer__user__is_demo_data",
                "sale_lot__fpo__admin__is_demo_data",
            )
        elif role == BUYER:
            qs = qs.filter(buyer=user)
        elif role == FARMER:
            qs = qs.filter(lines__listing__farmer__user=user).distinct()
        elif role == FPO_ROLE:
            qs = qs.filter(sale_lot__fpo__admin=user)
        else:
            qs = qs.none()
        return qs.order_by("-created_at")

    @idempotent
    def create(self, request, *args, **kwargs):
        s = OrderCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        order = services.place_order(request.user, d["listing"].pk, d["quantity"])
        return Response(self._detail(order), status=status.HTTP_201_CREATED)

    def _detail(self, order):
        fresh = self.get_queryset().get(pk=order.pk)
        return OrderSerializer(fresh, context={"request": self.request}).data

    def _act(self, request, name, **details):
        order = self.get_object()  # 404 for anyone who is not a party
        services.transition(order.pk, name, request.user, **details)
        return Response(self._detail(order))

    @extend_schema(request=ConfirmSerializer, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def confirm(self, request, pk=None):
        s = ConfirmSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return self._act(request, "confirm", **s.validated_data)

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"], url_path="advance-received")
    @idempotent
    def advance_received(self, request, pk=None):
        order = self.get_object()  # 404 for anyone who is not a party
        services.mark_advance_received(order.pk, request.user)
        return Response(self._detail(order))

    @extend_schema(request=DispatchSerializer, responses=OrderSerializer)
    @action(detail=True, methods=["post"], url_path="dispatch")
    @idempotent
    def dispatch_order(self, request, pk=None):
        s = DispatchSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return self._act(request, "dispatch", **s.validated_data)

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def deliver(self, request, pk=None):
        return self._act(request, "deliver")

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def complete(self, request, pk=None):
        return self._act(request, "complete")

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def cancel(self, request, pk=None):
        return self._act(request, "cancel")

    @extend_schema(request=OrderPaymentDeclareSerializer, responses=PaymentSerializer)
    @action(detail=True, methods=["post"], url_path="payments")
    @idempotent
    def declare_payment(self, request, pk=None):
        order = self.get_object()
        s = OrderPaymentDeclareSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        pay = services.declare_payment(
            order.pk, request.user, d["amount"], d["method"], d.get("upi_reference", "")
        )
        return Response(PaymentSerializer(pay).data, status=status.HTTP_201_CREATED)


class PaymentViewSet(ServiceErrorsMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = PaymentSerializer

    def get_permissions(self):
        return [IsAuthenticated(), roles_required(FARMER, FPO_ROLE, BUYER, ADMIN)()]

    def get_queryset(self):
        user = self.request.user
        qs = Payment.objects.select_related("payable__order")
        role = user.role_code
        if role == ADMIN:
            qs = access.confine(
                user,
                qs,
                "payable__order__buyer__is_demo_data",
                "payable__order__lines__listing__farmer__user__is_demo_data",
                "payable__order__sale_lot__fpo__admin__is_demo_data",
            )
        elif role == BUYER:
            qs = qs.filter(payable__order__buyer=user)
        elif role == FARMER:
            qs = qs.filter(payable__order__lines__listing__farmer__user=user).distinct()
        elif role == FPO_ROLE:
            qs = qs.filter(payable__order__sale_lot__fpo__admin=user)
        else:
            qs = qs.none()
        return qs.order_by("-created_at")

    @extend_schema(request=None, responses=PaymentSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def acknowledge(self, request, pk=None):
        pay = self.get_object()
        pay = services.acknowledge_payment(pay.pk, request.user)
        return Response(PaymentSerializer(pay).data)


# ---- sale lots ------------------------------------------------------------------------------


class SaleLotViewSet(
    ServiceErrorsMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = SaleLotSerializer

    def get_permissions(self):
        if self.action in ("create", "contribute", "close", "cancel"):
            return [IsAuthenticated(), roles_required(FPO_ROLE)()]
        if self.action == "buy":
            return [IsAuthenticated(), roles_required(BUYER)()]
        return [IsAuthenticated(), roles_required(FARMER, FPO_ROLE, BUYER, ADMIN)()]

    def get_queryset(self):
        user = self.request.user
        qs = SaleLot.objects.select_related("fpo", "crop", "unit").prefetch_related(
            "contributions__listing__farmer__user"
        )
        role = user.role_code
        if role == ADMIN:
            qs = access.confine(
                user,
                qs,
                "fpo__admin__is_demo_data",
                "contributions__listing__farmer__user__is_demo_data",
            )
        elif role == FPO_ROLE:
            qs = qs.filter(fpo__admin=user)
        elif role == BUYER:
            # Only lots that can actually be bought: open and with something in them.
            qs = qs.filter(status=SaleLot.OPEN, contributions__lot_open=True).distinct()
        elif role == FARMER:
            qs = qs.filter(contributions__listing__farmer__user=user).distinct()
        else:
            qs = qs.none()
        return qs.order_by("-created_at")

    @idempotent
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        fpo = FPO.objects.filter(admin=self.request.user).first()
        if fpo is None:
            raise ValidationError({"detail": "Register your FPO first."})
        serializer.save(fpo=fpo)

    @extend_schema(request=ContributeSerializer, responses=SaleLotSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def contribute(self, request, pk=None):
        lot = self.get_object()
        s = ContributeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        services.contribute_to_lot(lot.pk, d["listing"].pk, d["quantity"], request.user)
        return Response(self.get_serializer(self.get_queryset().get(pk=lot.pk)).data)

    @extend_schema(request=None, responses=SaleLotSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def close(self, request, pk=None):
        lot = self.get_object()
        services.close_lot(lot.pk, request.user)
        return Response(self.get_serializer(self.get_queryset().get(pk=lot.pk)).data)

    @extend_schema(request=None, responses=SaleLotSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def cancel(self, request, pk=None):
        lot = self.get_object()
        services.close_lot(lot.pk, request.user, cancel=True)
        return Response(self.get_serializer(SaleLot.objects.get(pk=lot.pk)).data)

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    @idempotent
    def buy(self, request, pk=None):
        lot = self.get_object()
        order = services.buy_lot(lot.pk, request.user)
        fresh = (
            Order.objects.select_related("buyer", "sale_lot__fpo")
            .prefetch_related("lines__listing__crop", "lines__listing__farmer__user", "lines__unit")
            .get(pk=order.pk)
        )
        return Response(
            OrderSerializer(fresh, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


__all__ = ["Q"]
