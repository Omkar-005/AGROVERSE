from django.contrib.gis.geos import GEOSException, LinearRing, Point, Polygon
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import (
    FPO,
    Document,
    Farm,
    FarmerProfile,
    FPOMembership,
    MembershipConsentLog,
    Notification,
    Role,
    Unit,
    User,
)
from .otp import OTPError, normalize_phone


class RejectStatusWritesMixin:
    """State changes go through named action endpoints, never a status field."""

    def to_internal_value(self, data):
        if hasattr(data, "keys") and "status" in data:
            raise serializers.ValidationError(
                {"status": "Status cannot be written directly. Use the action endpoint."}
            )
        return super().to_internal_value(data)


def _check_coord(pair):
    if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
        raise ValueError("coordinate must be [longitude, latitude]")
    lng, lat = float(pair[0]), float(pair[1])
    if not (-180 <= lng <= 180 and -90 <= lat <= 90):
        raise ValueError("coordinate out of range")
    return lng, lat


@extend_schema_field(OpenApiTypes.OBJECT)
class GeoJSONField(serializers.Field):
    """Point or Polygon as GeoJSON, SRID 4326, [longitude, latitude] order."""

    def __init__(self, geom_type, **kwargs):
        self.geom_type = geom_type
        super().__init__(**kwargs)

    def to_representation(self, value):
        if self.geom_type == "Point":
            return {"type": "Point", "coordinates": [value.x, value.y]}
        rings = [[list(c) for c in ring] for ring in value.coords]
        return {"type": "Polygon", "coordinates": rings}

    def to_internal_value(self, data):
        try:
            if not isinstance(data, dict) or data.get("type") != self.geom_type:
                raise ValueError(f"expected a GeoJSON {self.geom_type}")
            coords = data["coordinates"]
            if self.geom_type == "Point":
                lng, lat = _check_coord(coords)
                return Point(lng, lat, srid=4326)
            rings = [LinearRing([_check_coord(c) for c in ring], srid=4326) for ring in coords]
            poly = Polygon(*rings, srid=4326)
        except (ValueError, TypeError, KeyError, IndexError, GEOSException) as exc:
            raise serializers.ValidationError(f"Invalid {self.geom_type}: {exc}") from exc
        if poly.empty:
            raise serializers.ValidationError("Polygon has no area.")
        if not poly.valid:
            raise serializers.ValidationError("Polygon is not valid (self-intersecting?).")
        return poly


class UnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Unit
        fields = ["code", "name", "dimension"]


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["code", "name"]


# ---- auth --------------------------------------------------------------------------------


class PhoneField(serializers.CharField):
    def to_internal_value(self, data):
        try:
            return normalize_phone(super().to_internal_value(data))
        except OTPError as exc:
            raise serializers.ValidationError(str(exc)) from exc


class OTPRequestSerializer(serializers.Serializer):
    phone = PhoneField()
    # "register" refuses a phone that already has an account before any code is issued or sent.
    # "login" (the default) is the original behaviour: any number may ask for a code.
    purpose = serializers.ChoiceField(choices=["login", "register"], default="login")


class LoginSerializer(serializers.Serializer):
    phone = PhoneField()
    otp = serializers.CharField(min_length=6, max_length=6)


class PinLoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=40)
    pin = serializers.CharField(max_length=6, trim_whitespace=False)


class SetCredentialsSerializer(serializers.Serializer):
    # Required only for an account that has no username yet; never changeable afterwards.
    username = serializers.CharField(max_length=40, required=False)
    pin = serializers.CharField(max_length=6, trim_whitespace=False)


class RegisterSerializer(LoginSerializer):
    username = serializers.CharField(max_length=40)
    pin = serializers.CharField(max_length=6, trim_whitespace=False)
    name = serializers.CharField(max_length=120)
    role = serializers.SlugRelatedField(
        slug_field="code", queryset=Role.objects.filter(self_service=True)
    )


class MeSerializer(serializers.ModelSerializer):
    role = serializers.CharField(source="role.code", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)
    farmer_profile_id = serializers.SerializerMethodField()
    fpo_ids = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "phone", "username", "name", "role", "role_name", "preferred_language",
            "farmer_profile_id", "fpo_ids", "is_demo_data",
        ]  # fmt: skip
        read_only_fields = ["id", "phone", "username", "role", "role_name", "is_demo_data"]

    @extend_schema_field(OpenApiTypes.UUID)
    def get_farmer_profile_id(self, user):
        profile = getattr(user, "farmer_profile", None)
        return str(profile.id) if profile else None

    @extend_schema_field(serializers.ListField(child=serializers.UUIDField()))
    def get_fpo_ids(self, user):
        return [str(i) for i in user.managed_fpos.values_list("id", flat=True)]


# ---- farmers and farms -------------------------------------------------------------------


class FarmerProfileSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="user.name", required=False, allow_blank=True)
    phone = serializers.CharField(source="user.phone", read_only=True)
    land_area_unit = serializers.SlugRelatedField(
        slug_field="code", queryset=Unit.objects.all(), required=False, allow_null=True
    )
    operational_area_unit = serializers.SlugRelatedField(
        slug_field="code", queryset=Unit.objects.all(), required=False, allow_null=True
    )

    class Meta:
        model = FarmerProfile
        fields = [
            "id", "name", "phone", "village", "district", "land_area", "land_area_unit",
            "operational_area", "operational_area_unit", "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = ["id", "is_demo_data", "created_at"]

    def validate(self, attrs):
        for field in ("land_area", "operational_area"):
            area = attrs.get(field, getattr(self.instance, field, None))
            unit_field = f"{field}_unit"
            unit = attrs.get(unit_field, getattr(self.instance, unit_field, None))
            if (area is None) != (unit is None):
                raise serializers.ValidationError(f"{field} and {unit_field} go together.")
        return attrs

    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        if "name" in user_data:
            instance.user.name = user_data["name"]
            instance.user.save(update_fields=["name", "updated_at"])
        return super().update(instance, validated_data)


class FarmSerializer(serializers.ModelSerializer):
    location = GeoJSONField("Point")
    boundary = GeoJSONField("Polygon", required=False, allow_null=True)
    farmer_id = serializers.UUIDField(source="owner_id", read_only=True)
    farmer_name = serializers.CharField(source="owner.user.name", read_only=True)
    farmer = serializers.PrimaryKeyRelatedField(
        queryset=FarmerProfile.objects.all(), write_only=True, required=False
    )
    area_unit = serializers.SlugRelatedField(
        slug_field="code", queryset=Unit.objects.all(), required=False, allow_null=True
    )

    class Meta:
        model = Farm
        fields = [
            "id", "farmer_id", "farmer_name", "farmer", "name", "location", "boundary",
            "area", "area_unit", "irrigation_source", "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = ["id", "is_demo_data", "created_at"]

    def validate(self, attrs):
        area = attrs.get("area", getattr(self.instance, "area", None))
        unit = attrs.get("area_unit", getattr(self.instance, "area_unit", None))
        if (area is None) != (unit is None):
            raise serializers.ValidationError("area and area_unit go together.")
        if area is not None and area <= 0:
            raise serializers.ValidationError({"area": "Area must be greater than zero."})
        loc = attrs.get("location", getattr(self.instance, "location", None))
        boundary = attrs.get("boundary", getattr(self.instance, "boundary", None))
        if boundary is not None and loc is not None and not boundary.contains(loc):
            raise serializers.ValidationError({"boundary": "Boundary must contain the farm point."})
        return attrs


# ---- FPOs and consent --------------------------------------------------------------------


class FPOSerializer(serializers.ModelSerializer):
    location = GeoJSONField("Point", required=False, allow_null=True)
    admin_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = FPO
        fields = ["id", "name", "registration_number", "location", "admin_id", "is_demo_data"]
        read_only_fields = ["id", "admin_id", "is_demo_data"]


class MembershipSerializer(RejectStatusWritesMixin, serializers.ModelSerializer):
    fpo_name = serializers.CharField(source="fpo.name", read_only=True)
    farmer_id = serializers.UUIDField(read_only=True)
    farmer_name = serializers.CharField(source="farmer.user.name", read_only=True)
    farmer_phone = PhoneField(write_only=True, required=True)

    class Meta:
        model = FPOMembership
        fields = [
            "id", "fpo", "fpo_name", "farmer_id", "farmer_name", "farmer_phone", "scope",
            "consent_granted", "consent_granted_at", "consent_revoked_at", "is_demo_data",
        ]  # fmt: skip
        read_only_fields = [
            "id", "fpo", "scope", "consent_granted", "consent_granted_at",
            "consent_revoked_at", "is_demo_data",
        ]  # fmt: skip


class ConsentGrantSerializer(serializers.Serializer):
    scope = serializers.ChoiceField(choices=FPOMembership.SCOPES, default=FPOMembership.SCOPE_READ)


class ConsentLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = MembershipConsentLog
        fields = ["id", "action", "scope", "created_at"]


# ---- documents, notifications ------------------------------------------------------------


class DocumentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)

    class Meta:
        model = Document
        fields = [
            "id", "doc_type", "file", "original_name", "content_type", "size_bytes",
            "is_demo_data", "created_at",
        ]  # fmt: skip
        read_only_fields = ["id", "original_name", "content_type", "size_bytes", "is_demo_data"]


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "kind", "title", "body", "payload", "read_at", "created_at"]
        read_only_fields = fields
