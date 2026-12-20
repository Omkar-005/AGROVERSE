from decimal import Decimal

from rest_framework import serializers

from core.models import Farm, Payment, Unit
from core.serializers import GeoJSONField, RejectStatusWritesMixin

from . import services
from .models import (
    Crop,
    Delivery,
    Listing,
    ListingPhoto,
    Offer,
    OfferRevision,
    Order,
    OrderEvent,
    OrderLine,
    ProcurementRequirement,
    SaleLot,
    SaleLotContribution,
)

POSITIVE = Decimal("0")


class CropSerializer(serializers.ModelSerializer):
    class Meta:
        model = Crop
        fields = ["code", "name"]


class SlugUnit(serializers.SlugRelatedField):
    def __init__(self, **kwargs):
        super().__init__(slug_field="code", queryset=Unit.objects.all(), **kwargs)


class SlugCrop(serializers.SlugRelatedField):
    def __init__(self, **kwargs):
        super().__init__(slug_field="code", queryset=Crop.objects.all(), **kwargs)


class QuantityField(serializers.DecimalField):
    """DECIMAL(12,3), strictly positive."""

    def __init__(self, **kwargs):
        super().__init__(max_digits=12, decimal_places=3, min_value=Decimal("0.001"), **kwargs)


class PriceField(serializers.DecimalField):
    """DECIMAL(12,2), never negative."""

    def __init__(self, **kwargs):
        super().__init__(max_digits=12, decimal_places=2, min_value=Decimal("0"), **kwargs)


# ---- listings -------------------------------------------------------------------------------


class ListingPhotoSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(write_only=True, required=True)

    class Meta:
        model = ListingPhoto
        fields = ["id", "image", "original_name", "content_type", "created_at"]
        read_only_fields = ["id", "original_name", "content_type", "created_at"]


class ListingSerializer(RejectStatusWritesMixin, serializers.ModelSerializer):
    crop = SlugCrop()
    unit = SlugUnit()
    quantity = QuantityField()
    price_per_unit = PriceField()
    committed_quantity = serializers.DecimalField(max_digits=12, decimal_places=3, read_only=True)
    available_quantity = serializers.DecimalField(max_digits=12, decimal_places=3, read_only=True)
    location = GeoJSONField("Point")
    farm = serializers.PrimaryKeyRelatedField(
        queryset=Farm.objects.all(), required=False, allow_null=True
    )
    farmer_id = serializers.UUIDField(read_only=True)
    farmer_name = serializers.CharField(source="farmer.user.name", read_only=True)
    photos = ListingPhotoSerializer(many=True, read_only=True)

    class Meta:
        model = Listing
        fields = [
            "id", "farmer_id", "farmer_name", "farm", "crop", "grade", "quantity", "unit",
            "committed_quantity", "available_quantity", "price_per_unit", "available_from",
            "harvest_date", "location", "location_name", "description", "status", "photos",
            "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = ["id", "status", "is_demo_data", "created_at"]

    def validate_farm(self, farm):
        request = self.context["request"]
        if farm is not None and farm.owner.user_id != request.user.id:
            raise serializers.ValidationError("Choose one of your own farms.")
        return farm

    def validate(self, attrs):
        if self.instance is not None:
            new_qty = attrs.get("quantity", self.instance.quantity)
            if new_qty < self.instance.committed_quantity:
                raise serializers.ValidationError(
                    {"quantity": "Cannot be less than the quantity already committed to orders."}
                )
        return attrs


# ---- requirements & matching ------------------------------------------------------------------


class RequirementSerializer(RejectStatusWritesMixin, serializers.ModelSerializer):
    crop = SlugCrop()
    unit = SlugUnit()
    quantity = QuantityField()
    max_price_per_unit = PriceField()
    location = GeoJSONField("Point")
    radius_km = serializers.IntegerField(min_value=1, max_value=1000, default=100)

    class Meta:
        model = ProcurementRequirement
        fields = [
            "id", "crop", "quantity", "unit", "max_price_per_unit", "min_grade", "needed_by",
            "location", "radius_km", "status", "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = ["id", "status", "is_demo_data", "created_at"]


class MatchExplanationSerializer(serializers.Serializer):
    key = serializers.CharField()
    params = serializers.DictField(child=serializers.CharField())
    text = serializers.CharField()


class MatchComponentSerializer(serializers.Serializer):
    name = serializers.CharField()
    score = serializers.FloatField()
    weight = serializers.FloatField()


class ListingMatchSerializer(serializers.Serializer):
    score = serializers.FloatField()
    distance_km = serializers.FloatField()
    components = MatchComponentSerializer(many=True)
    explanations = MatchExplanationSerializer(many=True)
    listing = ListingSerializer()


class RequirementMatchSerializer(serializers.Serializer):
    score = serializers.FloatField()
    distance_km = serializers.FloatField()
    components = MatchComponentSerializer(many=True)
    explanations = MatchExplanationSerializer(many=True)
    requirement = RequirementSerializer()


# ---- offers ---------------------------------------------------------------------------------


class OfferRevisionSerializer(serializers.ModelSerializer):
    class Meta:
        model = OfferRevision
        fields = ["round", "by", "quantity", "price_per_unit", "note", "created_at"]


class OfferSerializer(RejectStatusWritesMixin, serializers.ModelSerializer):
    listing = serializers.PrimaryKeyRelatedField(queryset=Listing.objects.all())
    quantity = QuantityField(write_only=True)
    price_per_unit = PriceField(write_only=True)
    note = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=300)
    revisions = OfferRevisionSerializer(many=True, read_only=True)
    buyer_id = serializers.UUIDField(read_only=True)
    buyer_name = serializers.CharField(source="buyer.name", read_only=True)
    crop = serializers.CharField(source="listing.crop.code", read_only=True)
    unit = serializers.CharField(source="listing.unit.code", read_only=True)
    whose_turn = serializers.SerializerMethodField()
    my_side = serializers.SerializerMethodField()

    class Meta:
        model = Offer
        fields = [
            "id", "listing", "crop", "unit", "buyer_id", "buyer_name", "status", "quantity",
            "price_per_unit", "note", "revisions", "whose_turn", "my_side", "is_demo_data",
            "created_at",
        ]  # fmt: skip
        read_only_fields = ["id", "status", "is_demo_data", "created_at"]

    def get_whose_turn(self, offer) -> str | None:
        if offer.status != Offer.OPEN:
            return None
        last = max(offer.revisions.all(), key=lambda r: r.round)
        return OfferRevision.SELLER if last.by == OfferRevision.BUYER else OfferRevision.BUYER

    def get_my_side(self, offer) -> str | None:
        return services._offer_party(offer, self.context["request"].user)


class CounterSerializer(serializers.Serializer):
    quantity = QuantityField()
    price_per_unit = PriceField()
    note = serializers.CharField(required=False, allow_blank=True, max_length=300)


# ---- orders ---------------------------------------------------------------------------------


class OrderLineSerializer(serializers.ModelSerializer):
    crop = serializers.CharField(source="listing.crop.code", read_only=True)
    unit = serializers.CharField(source="unit.code", read_only=True)
    farmer_name = serializers.CharField(source="listing.farmer.user.name", read_only=True)

    class Meta:
        model = OrderLine
        fields = [
            "id", "listing", "crop", "farmer_name", "quantity", "unit", "price_per_unit",
            "line_total", "committed",
        ]  # fmt: skip


class OrderEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.name", read_only=True)

    class Meta:
        model = OrderEvent
        fields = ["action", "from_status", "to_status", "actor_name", "created_at"]


class DeliverySerializer(serializers.ModelSerializer):
    class Meta:
        model = Delivery
        fields = ["transporter", "vehicle_number", "dispatched_at", "delivered_at", "notes"]


class PaymentSerializer(serializers.ModelSerializer):
    order = serializers.SerializerMethodField()

    def get_order(self, payment) -> str:
        return str(payment.payable.order.pk)

    class Meta:
        model = Payment
        fields = [
            "id",
            "order",
            "amount",
            "method",
            "is_advance",
            "upi_reference",
            "acknowledged_at",
            "created_at",
        ]
        read_only_fields = fields


class OrderSerializer(RejectStatusWritesMixin, serializers.ModelSerializer):
    lines = OrderLineSerializer(many=True, read_only=True)
    events = OrderEventSerializer(many=True, read_only=True)
    delivery = DeliverySerializer(read_only=True)
    payments = serializers.SerializerMethodField()
    payment_status = serializers.SerializerMethodField()
    amount_declared = serializers.SerializerMethodField()
    amount_remaining = serializers.SerializerMethodField()
    transitions = serializers.SerializerMethodField()
    main_path = serializers.SerializerMethodField()
    buyer_name = serializers.CharField(source="buyer.name", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "buyer_id", "buyer_name", "sale_lot", "offer", "status", "total_amount",
            "payment_status", "amount_declared", "amount_remaining", "main_path", "transitions",
            "lines", "events", "delivery", "advance_percent", "advance_amount",
            "advance_received_at", "seller_contact_phone",
            "payments", "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = fields

    seller_contact_phone = serializers.SerializerMethodField()

    def get_seller_contact_phone(self, order) -> str | None:
        """The farmer's contact phone. A buyer gets it only once the farmer has confirmed."""
        user = self.context["request"].user
        if order.buyer_id == user.id and order.status not in services.PHONE_VISIBLE_TO_BUYER:
            return None
        farmers = {line.listing.farmer_id: line.listing.farmer for line in order.lines.all()}
        if len(farmers) != 1:
            return None  # a pooled lot has no single farmer to call
        return next(iter(farmers.values())).contact_phone or None

    def get_payments(self, order) -> list[dict]:
        if not order.payable_id:
            return []
        rows = order.payable.payments.select_related("payable__order").order_by("created_at")
        return PaymentSerializer(rows, many=True).data

    def get_payment_status(self, order) -> str:
        return services.payment_status(order)

    def get_amount_declared(self, order) -> str:
        return str(services.declared_total(order))

    def get_amount_remaining(self, order) -> str:
        return str(order.total_amount - services.declared_total(order))

    def get_main_path(self, order) -> list[str]:
        return services.MAIN_PATH

    def get_transitions(self, order) -> list[dict]:
        return services.available_transitions(order, self.context["request"].user)


class OrderCreateSerializer(serializers.Serializer):
    listing = serializers.PrimaryKeyRelatedField(queryset=Listing.objects.all())
    quantity = QuantityField()


class DispatchSerializer(serializers.Serializer):
    transporter = serializers.CharField(required=False, allow_blank=True, max_length=120)
    vehicle_number = serializers.CharField(required=False, allow_blank=True, max_length=30)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=300)


class ConfirmSerializer(serializers.Serializer):
    advance_percent = serializers.IntegerField(
        required=False, default=0, min_value=0, max_value=services.MAX_ADVANCE_PERCENT
    )


class OrderPaymentDeclareSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    method = serializers.ChoiceField(choices=Payment.DECLARABLE_METHODS)
    upi_reference = serializers.CharField(required=False, allow_blank=True, max_length=60)


# ---- sale lots ------------------------------------------------------------------------------


class ContributionSerializer(serializers.ModelSerializer):
    farmer_name = serializers.CharField(source="listing.farmer.user.name", read_only=True)
    farmer_id = serializers.UUIDField(source="listing.farmer_id", read_only=True)

    class Meta:
        model = SaleLotContribution
        fields = ["id", "listing", "farmer_id", "farmer_name", "quantity", "lot_open"]


class SaleLotSerializer(RejectStatusWritesMixin, serializers.ModelSerializer):
    crop = SlugCrop()
    unit = SlugUnit()
    price_per_unit = PriceField()
    contributions = ContributionSerializer(many=True, read_only=True)
    total_quantity = serializers.SerializerMethodField()
    fpo_name = serializers.CharField(source="fpo.name", read_only=True)

    class Meta:
        model = SaleLot
        fields = [
            "id", "fpo", "fpo_name", "crop", "unit", "title", "price_per_unit", "status",
            "contributions", "total_quantity", "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = ["id", "fpo", "status", "is_demo_data", "created_at"]

    def get_total_quantity(self, lot) -> str:
        return str(sum((c.quantity for c in lot.contributions.all()), Decimal("0")))


class ContributeSerializer(serializers.Serializer):
    listing = serializers.PrimaryKeyRelatedField(queryset=Listing.objects.all())
    quantity = QuantityField()
