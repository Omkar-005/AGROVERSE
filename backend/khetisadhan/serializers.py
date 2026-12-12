from decimal import Decimal

from rest_framework import serializers

from core.models import Unit
from core.serializers import GeoJSONField, RejectStatusWritesMixin

from . import services
from .models import AvailabilityWindow, Booking, Resource, ResourceCategory


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceCategory
        fields = ["code", "name", "kind"]


class ResourceSerializer(serializers.ModelSerializer):
    category = serializers.SlugRelatedField(
        slug_field="code", queryset=ResourceCategory.objects.all()
    )
    category_kind = serializers.CharField(source="category.kind", read_only=True)
    capacity_unit = serializers.SlugRelatedField(
        slug_field="code", queryset=Unit.objects.all(), required=False, allow_null=True
    )
    rate = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0"))
    capacity_quantity = serializers.DecimalField(
        max_digits=12, decimal_places=3, min_value=Decimal("0.001"), required=False, allow_null=True
    )
    location = GeoJSONField("Point")
    owner_id = serializers.UUIDField(read_only=True)
    owner_name = serializers.CharField(source="owner.name", read_only=True)
    distance_km = serializers.SerializerMethodField()

    class Meta:
        model = Resource
        fields = [
            "id", "owner_id", "owner_name", "category", "category_kind", "name", "description",
            "location", "district", "rate", "rate_unit", "capacity_quantity", "capacity_unit",
            "is_active", "is_demo_data", "distance_km", "created_at",
        ]  # fmt: skip
        read_only_fields = ["id", "is_demo_data", "created_at"]

    def get_distance_km(self, obj) -> float | None:
        d = getattr(obj, "distance_m", None)
        return None if d is None else round(d.m / 1000, 1)

    def validate(self, attrs):
        category = attrs.get("category") or getattr(self.instance, "category", None)
        qty = attrs.get("capacity_quantity", getattr(self.instance, "capacity_quantity", None))
        unit = attrs.get("capacity_unit", getattr(self.instance, "capacity_unit", None))
        request = self.context.get("request")
        if category and request and "category" in attrs:
            labour_role = request.user.role_code == "labour_provider"
            if labour_role != (category.kind == ResourceCategory.LABOUR):
                raise serializers.ValidationError(
                    {"category": "This kind of resource does not match your provider role."}
                )
        kind = category.kind if category else None
        shared = kind in (ResourceCategory.STORAGE, ResourceCategory.LABOUR)
        if shared and (qty is None or unit is None):
            raise serializers.ValidationError(
                {"capacity_quantity": "Storage and crews need a capacity and a unit."}
            )
        if category and not shared and (qty is not None or unit is not None):
            raise serializers.ValidationError(
                {"capacity_quantity": "Only storage and crews have a capacity."}
            )
        rate_unit = attrs.get("rate_unit") or getattr(self.instance, "rate_unit", None)
        if kind == ResourceCategory.LABOUR and rate_unit != Resource.HEAD_DAY:
            raise serializers.ValidationError({"rate_unit": "Crews are priced per head per day."})
        if kind == ResourceCategory.MACHINERY and rate_unit == Resource.HEAD_DAY:
            raise serializers.ValidationError(
                {"rate_unit": "Machinery is priced per hour or per day."}
            )
        return attrs


class WindowSerializer(serializers.ModelSerializer):
    class Meta:
        model = AvailabilityWindow
        fields = ["id", "starts_at", "ends_at"]
        read_only_fields = ["id"]


class BookingSerializer(RejectStatusWritesMixin, serializers.ModelSerializer):
    resource = serializers.PrimaryKeyRelatedField(queryset=Resource.objects.filter(is_active=True))
    resource_name = serializers.CharField(source="resource.name", read_only=True)
    category = serializers.CharField(source="resource.category.code", read_only=True)
    owner_name = serializers.CharField(source="resource.owner.name", read_only=True)
    requester_name = serializers.CharField(source="requester.name", read_only=True)
    quantity = serializers.DecimalField(
        max_digits=12, decimal_places=3, min_value=Decimal("0.001"), required=False, allow_null=True
    )
    unit = serializers.CharField(source="resource.capacity_unit.code", read_only=True, default=None)
    transitions = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    amount_declared = serializers.SerializerMethodField()
    amount_remaining = serializers.SerializerMethodField()
    payments = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            "id", "resource", "resource_name", "category", "owner_name", "requester_name",
            "starts_at", "ends_at", "quantity", "unit", "status", "note", "total_price",
            "decided_at", "decision_note", "needs_reconfirmation", "reconfirmation_reason",
            "billed_units", "billing_unit", "payment_status", "amount_declared", "amount_remaining",
            "payments", "transitions", "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = [
            "id", "status", "total_price", "decided_at", "decision_note", "needs_reconfirmation",
            "reconfirmation_reason", "billed_units", "billing_unit", "is_demo_data", "created_at",
        ]  # fmt: skip

    def get_payment_status(self, booking) -> str:
        return services.payment_summary(booking)["status"]

    def get_amount_declared(self, booking) -> str:
        return services.payment_summary(booking)["declared"]

    def get_amount_remaining(self, booking) -> str | None:
        return services.payment_summary(booking)["remaining"]

    def get_payments(self, booking) -> list[dict]:
        return services.payment_summary(booking)["payments"]

    def get_transitions(self, booking) -> list[str]:
        return services.transitions_for(booking, self.context["request"].user)


class QuoteSerializer(serializers.Serializer):
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()
    quantity = serializers.DecimalField(
        max_digits=12, decimal_places=3, min_value=Decimal("0.001"), required=False, allow_null=True
    )

    def validate(self, attrs):
        if attrs["ends_at"] <= attrs["starts_at"]:
            raise serializers.ValidationError({"ends_at": "The booking must end after it starts."})
        return attrs


class BookingPaymentDeclareSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    method = serializers.ChoiceField(choices=["upi", "cash", "bank"])
    upi_reference = serializers.CharField(required=False, allow_blank=True, max_length=60)


class AcknowledgeSerializer(serializers.Serializer):
    payment = serializers.UUIDField()


class DecisionSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True, max_length=300)
