from decimal import Decimal

from rest_framework import serializers

from core.models import Unit
from core.serializers import RejectStatusWritesMixin

from .models import ResidueBatch


class BatchSerializer(RejectStatusWritesMixin, serializers.ModelSerializer):
    crop = serializers.CharField(source="crop_code", read_only=True)
    unit = serializers.SlugRelatedField(slug_field="code", read_only=True)
    farm_count = serializers.SerializerMethodField()

    class Meta:
        model = ResidueBatch
        fields = [
            "id", "crop", "completed_on", "status", "quantity", "unit", "farm_count",
            "suggested_vehicles", "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = fields

    def get_farm_count(self, batch) -> int:
        return batch.sources.count()


class DeclareQuantitySerializer(serializers.Serializer):
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    unit = serializers.SlugRelatedField(slug_field="code", queryset=Unit.objects.all())
