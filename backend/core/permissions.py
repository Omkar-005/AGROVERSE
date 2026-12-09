from rest_framework.permissions import SAFE_METHODS, BasePermission

from . import access


class RolePermission(BasePermission):
    """Layer 1: the role on the route. Subclass via roles_required()."""

    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role_code in self.allowed_roles)


def roles_required(*codes: str) -> type[RolePermission]:
    return type("RolesRequired_" + "_".join(codes), (RolePermission,), {"allowed_roles": codes})


class FarmObjectPermission(BasePermission):
    """Layer 2b: visible is not the same as writable (a read-scope FPO gets 403 on write)."""

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return access.can_write_farm(request.user, obj)


class FarmerObjectPermission(BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        return obj.user_id == request.user.id or access.is_admin(request.user)
