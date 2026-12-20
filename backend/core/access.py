"""Who can see and change what. Used by get_queryset (layer 2 of permissions)."""

from .constants import RoleCode
from .models import Farm, FarmerProfile, FPOMembership

READ_SCOPES = (FPOMembership.SCOPE_READ, FPOMembership.SCOPE_MANAGE)
MANAGE_SCOPES = (FPOMembership.SCOPE_MANAGE,)


def is_admin(user) -> bool:
    return user.is_authenticated and user.role_code == RoleCode.PLATFORM_ADMIN


def is_demo_admin(user) -> bool:
    return is_admin(user) and user.is_demo_data


def confine(user, qs, *non_demo_paths):
    """A demo admin signs in with the shared demo PIN, so it only ever sees demo records.

    Each path names a flag that must not be False for a record to be kept; a record with any
    real person on it disappears (the caller then answers 404). Everyone else is unchanged.
    """
    if not is_demo_admin(user):
        return qs
    for path in non_demo_paths:
        qs = qs.exclude(**{path: False})
    return qs


def consented_farmer_ids(user, scopes):
    """Farmers whose consent to this user's FPO is live right now (queried every call)."""
    return FPOMembership.objects.filter(
        fpo__admin=user, consent_granted=True, scope__in=scopes
    ).values("farmer_id")


def farmers_visible_to(user):
    qs = FarmerProfile.objects.select_related("user", "land_area_unit")
    if is_admin(user):
        return confine(user, qs, "user__is_demo_data")
    if user.role_code == RoleCode.FARMER:
        return qs.filter(user=user)
    if user.role_code == RoleCode.FPO:
        return qs.filter(id__in=consented_farmer_ids(user, READ_SCOPES))
    return qs.none()


def farms_visible_to(user):
    qs = Farm.objects.select_related("owner", "owner__user", "area_unit")
    if is_admin(user):
        return confine(user, qs, "owner__user__is_demo_data")
    if user.role_code == RoleCode.FARMER:
        return qs.filter(owner__user=user)
    if user.role_code == RoleCode.FPO:
        return qs.filter(owner_id__in=consented_farmer_ids(user, READ_SCOPES))
    return qs.none()


def can_manage_farmer(user, farmer: FarmerProfile) -> bool:
    if is_admin(user):
        return farmer.user.is_demo_data or not user.is_demo_data
    if user.role_code == RoleCode.FARMER:
        return farmer.user_id == user.id
    if user.role_code == RoleCode.FPO:
        return consented_farmer_ids(user, MANAGE_SCOPES).filter(farmer_id=farmer.id).exists()
    return False


def can_write_farm(user, farm: Farm) -> bool:
    return can_manage_farmer(user, farm.owner)
