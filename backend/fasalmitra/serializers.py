from decimal import Decimal

from rest_framework import serializers

from core.models import Farm, Unit
from core.serializers import RejectStatusWritesMixin
from khetisadhan import services as equipment

from . import services
from .models import AttendanceRecord, CropPlan, HarvestOperation, SaleCommitment


class CommitmentSerializer(serializers.ModelSerializer):
    unit = serializers.CharField(source="unit.code")

    class Meta:
        model = SaleCommitment
        fields = ["order_id", "quantity", "unit"]


class PlanSerializer(RejectStatusWritesMixin, serializers.ModelSerializer):
    """`harvest_date` is set once at creation and then only by the change-harvest-date action."""

    farm = serializers.PrimaryKeyRelatedField(
        queryset=Farm.objects.all(), required=False, allow_null=True
    )
    crop = serializers.CharField(source="crop_code", max_length=40)
    commitments = CommitmentSerializer(many=True, read_only=True)
    bookings = serializers.SerializerMethodField()

    class Meta:
        model = CropPlan
        fields = [
            "id", "name", "crop", "farm", "sowing_date", "harvest_date", "status", "source",
            "suggested_machinery", "commitments", "bookings", "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = [
            "id", "status", "source", "suggested_machinery", "is_demo_data", "created_at",
        ]  # fmt: skip

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None and not self.context.get("creating"):
            fields["harvest_date"].read_only = True  # only the named action moves it
        return fields

    def validate_farm(self, farm):
        user = self.context["request"].user
        if farm is not None and farm.owner.user_id != user.id:
            raise serializers.ValidationError("Choose one of your own farms.")
        return farm

    def validate(self, attrs):
        if self.instance is None and not attrs.get("harvest_date"):
            raise serializers.ValidationError({"harvest_date": "A harvest date is required."})
        return attrs

    def get_bookings(self, plan) -> list[dict]:
        links = list(plan.plan_bookings.all())
        live = equipment.booking_summaries([x.booking_id for x in links])
        out = []
        for link in links:
            row = live.get(str(link.booking_id))
            if row:
                out.append(
                    {
                        **row,
                        "purpose": link.purpose,
                        "heads_booked": row["quantity"] if row["kind"] == "labour" else None,
                        "person_days": services.person_days(link.booking_id)
                        if row["kind"] == "labour"
                        else None,
                    }
                )
        return out


class AttachSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField()
    purpose = serializers.CharField(required=False, allow_blank=True, max_length=60)


class ChangeDateSerializer(serializers.Serializer):
    harvest_date = serializers.DateField()
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300)


class AttendanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = AttendanceRecord
        fields = ["id", "booking_id", "work_date", "workers_present", "note"]
        read_only_fields = ["id"]


class AttendanceInputSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField()
    work_date = serializers.DateField()
    workers_present = serializers.IntegerField(min_value=0, max_value=1000)
    note = serializers.CharField(required=False, allow_blank=True, max_length=300)


class HarvestFarmInputSerializer(serializers.Serializer):
    farm = serializers.PrimaryKeyRelatedField(queryset=Farm.objects.all())
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    unit = serializers.SlugRelatedField(slug_field="code", queryset=Unit.objects.all())


class CompleteHarvestSerializer(serializers.Serializer):
    completed_on = serializers.DateField()
    farms = HarvestFarmInputSerializer(many=True, allow_empty=False)


class HarvestOperationSerializer(serializers.ModelSerializer):
    farms = serializers.SerializerMethodField()

    class Meta:
        model = HarvestOperation
        fields = ["id", "plan", "completed_on", "farms"]

    def get_farms(self, op) -> list[dict]:
        return [
            {
                "farm_id": str(f.farm_id),
                "name": f.farm_name,
                "quantity": str(f.quantity),
                "unit": f.unit.code,
            }
            for f in op.farms.select_related("unit")
        ]
