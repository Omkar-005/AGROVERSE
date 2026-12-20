from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.db import IntegrityError, connection, transaction
from django.http import FileResponse
from django.urls import reverse
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from coordination import outbox

from . import access, pin
from .constants import RoleCode
from .idempotency import idempotent
from .models import (
    FPO,
    AuditLog,
    Document,
    FarmerProfile,
    FPOMembership,
    MembershipConsentLog,
    Notification,
    Role,
    Unit,
    User,
)
from .notifications import notify_users
from .permissions import (
    FarmerObjectPermission,
    FarmObjectPermission,
    roles_required,
)
from .serializers import (
    ChangePinSerializer,
    ConsentGrantSerializer,
    ConsentLogSerializer,
    DocumentSerializer,
    FarmerProfileSerializer,
    FarmSerializer,
    FPOSerializer,
    MembershipSerializer,
    MeSerializer,
    NotificationSerializer,
    PinLoginSerializer,
    RegisterSerializer,
    ResetPinSerializer,
    RoleSerializer,
    UnitSerializer,
)
from .services import audit

# ---- auth --------------------------------------------------------------------------------


def tokens_for(user: User) -> dict:
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role_code
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def _coded(code: str, detail: str, http_status: int = 400) -> Response:
    return Response({"detail": detail, "code": code}, status=http_status)


CREDENTIAL_MESSAGES = {
    "username_invalid": "Enter a username (up to 40 characters).",
    "username_reserved": "That username is not available. Please choose another.",
    "pin_invalid": "The PIN must be exactly 6 digits.",
    "weak_pin": "That PIN is too easy to guess. Choose a different one.",
}


class RegisterView(APIView):
    """Create an account from a name, a role, a username and a PIN. No phone number, no SMS."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_scope = "register"

    @extend_schema(request=RegisterSerializer, responses={201: MeSerializer})
    def post(self, request):
        s = RegisterSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        username = pin.normalize_username(d["username"])
        problem = pin.username_problem(username) or pin.pin_problem(d["pin"])
        if problem:
            return _coded(problem, CREDENTIAL_MESSAGES[problem])
        if User.objects.filter(username=username).exists():
            return _coded("username_taken", "That username is taken.", 409)
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    None, d["role"].code, name=d["name"], username=username
                )
                pin.set_pin(user, d["pin"])
                user.save(
                    update_fields=[
                        "password", "failed_pin_attempts", "pin_locked_until", "must_change_pin"
                    ]
                )  # fmt: skip
                if d["role"].code == RoleCode.FARMER:
                    FarmerProfile.objects.create(user=user)
        except IntegrityError:
            # Two registrations raced for the same username; the database decided.
            return _coded("username_taken", "That username is taken.", 409)
        user = User.objects.get(pk=user.pk)
        return Response(
            {**tokens_for(user), "user": MeSerializer(user).data}, status=status.HTTP_201_CREATED
        )


class PinLoginView(APIView):
    """Daily sign-in: username + 6 digit PIN. No phone number, no SMS."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_scope = "pin_login"

    @extend_schema(request=PinLoginSerializer, responses={200: MeSerializer})
    def post(self, request):
        s = PinLoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            user = pin.pin_login(s.validated_data["username"], s.validated_data["pin"])
        except pin.AccountLocked as exc:
            response = Response(
                {
                    "detail": "Too many wrong PINs. Try again later.",
                    "code": "account_locked",
                    "params": {"minutes": str(max(1, -(-exc.retry_after // 60)))},
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
            response["Retry-After"] = str(exc.retry_after)
            return response
        except pin.PinError:
            return _coded("invalid_credentials", "Wrong username or PIN.", 401)
        return Response({**tokens_for(user), "user": MeSerializer(user).data})


class ChangePinView(APIView):
    """Choose a new PIN while signed in. Required after an admin issued a temporary PIN."""

    throttle_scope = "pin_login"

    @extend_schema(request=ChangePinSerializer, responses={200: MeSerializer})
    @idempotent
    def post(self, request):
        s = ChangePinSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if user.is_staff or user.is_superuser:
            raise PermissionDenied("Staff accounts do not use a PIN.")
        problem = pin.pin_problem(s.validated_data["pin"], user.phone or "")
        if problem:
            return _coded(problem, CREDENTIAL_MESSAGES[problem])
        pin.set_pin(user, s.validated_data["pin"])
        user.save(
            update_fields=["password", "failed_pin_attempts", "pin_locked_until", "must_change_pin"]
        )
        return Response(MeSerializer(user).data)


class ResetPinView(APIView):
    """A platform admin issues a temporary PIN to a person who forgot theirs.

    The temporary PIN is returned once, in this response only. It is not logged, not stored in
    plain text and not kept by the idempotency table (this view is deliberately not @idempotent: a
    retry simply issues a new one). The person must choose their own PIN at their next sign-in.
    """

    permission_classes = [IsAuthenticated, roles_required(RoleCode.PLATFORM_ADMIN)]

    @extend_schema(request=ResetPinSerializer, responses={200: None})
    def post(self, request):
        s = ResetPinSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        username = pin.normalize_username(s.validated_data["username"])
        with transaction.atomic():
            target = (
                User.objects.select_for_update().filter(username=username, is_active=True).first()
            )
            if (
                target is None
                or target.is_staff
                or target.is_superuser
                or target.pk == request.user.pk
                or (request.user.is_demo_data and not target.is_demo_data)
            ):
                return _coded("user_not_found", "No account can be reset with that username.", 404)
            temporary = pin.temporary_pin()
            pin.set_pin(target, temporary, must_change=True)
            target.save(
                update_fields=[
                    "password",
                    "failed_pin_attempts",
                    "pin_locked_until",
                    "must_change_pin",
                ]
            )
            audit(request.user, "pin.reset", "user", target.pk, reason_code="SUPPORT_REQUEST")
        response = Response({"username": target.username, "temporary_pin": temporary})
        response["Cache-Control"] = "no-store"
        return response


class DemoAccountsView(APIView):
    """Demo sign-in details for evaluators. 404 unless DEMO_LOGIN_ENABLED is switched on."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(responses={200: None})
    def get(self, request):
        if not settings.DEMO_LOGIN_ENABLED:
            raise NotFound()
        accounts = []
        seen: dict[str, int] = {}
        users = User.objects.filter(
            is_demo_data=True,
            is_active=True,
            is_staff=False,
            is_superuser=False,
            username__isnull=False,
        ).order_by("role__code", "username")
        for u in users:
            if seen.get(u.role_code, 0) >= 2:
                continue
            seen[u.role_code] = seen.get(u.role_code, 0) + 1
            accounts.append({"username": u.username, "role": u.role_code, "name": u.name})
        return Response({"pin": settings.DEMO_LOGIN_PIN, "accounts": accounts})


class MeView(APIView):
    @extend_schema(responses=MeSerializer)
    def get(self, request):
        return Response(MeSerializer(request.user).data)

    @extend_schema(request=MeSerializer, responses=MeSerializer)
    def patch(self, request):
        s = MeSerializer(request.user, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


class RoleViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Self-service roles, for the register screen."""

    permission_classes = [AllowAny]
    authentication_classes: list = []
    serializer_class = RoleSerializer
    pagination_class = None
    queryset = Role.objects.filter(self_service=True).order_by("name")


class UnitViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = UnitSerializer
    pagination_class = None
    queryset = Unit.objects.order_by("dimension", "code")


# ---- farmers and farms -------------------------------------------------------------------


class FarmerViewSet(
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = FarmerProfileSerializer
    permission_classes = [
        IsAuthenticated,
        roles_required(RoleCode.FARMER, RoleCode.FPO, RoleCode.PLATFORM_ADMIN),
        FarmerObjectPermission,
    ]

    def get_queryset(self):
        return access.farmers_visible_to(self.request.user).order_by("created_at")

    @action(detail=False, methods=["get", "patch"], url_path="me")
    def me(self, request):
        if request.user.role_code != RoleCode.FARMER:
            raise PermissionDenied("Only farmers have a farmer profile.")
        profile = request.user.farmer_profile
        if request.method == "GET":
            return Response(self.get_serializer(profile).data)
        s = self.get_serializer(profile, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        with transaction.atomic():
            s.save()
            # Editing the profile can open a scheme the farmer did not qualify for before. core
            # must not call into a module, so it says what happened and yojanamitra listens.
            outbox.emit(
                "farmer.profile_updated",
                source_module="core",
                payload={"farmer_id": str(profile.pk)},
                aggregate_type="farmer_profile",
                aggregate_id=profile.pk,
            )
        return Response(s.data)


class FarmViewSet(viewsets.ModelViewSet):
    serializer_class = FarmSerializer
    permission_classes = [
        IsAuthenticated,
        roles_required(RoleCode.FARMER, RoleCode.FPO, RoleCode.PLATFORM_ADMIN),
        FarmObjectPermission,
    ]

    def get_queryset(self):
        return access.farms_visible_to(self.request.user).order_by("created_at")

    def perform_create(self, serializer):
        user = self.request.user
        owner = serializer.validated_data.pop("farmer", None)
        if owner is None:
            if user.role_code != RoleCode.FARMER:
                raise ValidationError({"farmer": "Required when not creating your own farm."})
            owner = user.farmer_profile
        if not access.can_manage_farmer(user, owner):
            raise PermissionDenied("You may not add farms for this farmer.")
        serializer.save(owner=owner)

    def perform_update(self, serializer):
        serializer.validated_data.pop("farmer", None)  # ownership never moves
        serializer.save()


# ---- FPOs and consent --------------------------------------------------------------------


class FPOViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = FPOSerializer

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated(), roles_required(RoleCode.FPO)()]
        if self.action in ("update", "partial_update"):
            return [IsAuthenticated(), roles_required(RoleCode.FPO, RoleCode.PLATFORM_ADMIN)()]
        return [IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        qs = FPO.objects.order_by("created_at")
        if access.is_admin(user):
            return access.confine(user, qs, "admin__is_demo_data")
        if user.role_code == RoleCode.FPO:
            return qs.filter(admin=user)
        if user.role_code == RoleCode.FARMER:
            return qs.filter(memberships__farmer__user=user).distinct()
        return qs.none()

    def perform_create(self, serializer):
        if FPO.objects.filter(admin=self.request.user).exists():
            raise ValidationError({"detail": "You have already registered an FPO."})
        serializer.save(admin=self.request.user)


class MembershipViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = MembershipSerializer

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated(), roles_required(RoleCode.FPO)()]
        if self.action in ("grant_consent", "revoke_consent"):
            return [IsAuthenticated(), roles_required(RoleCode.FARMER)()]
        return [
            IsAuthenticated(),
            roles_required(RoleCode.FPO, RoleCode.FARMER, RoleCode.PLATFORM_ADMIN)(),
        ]

    def get_queryset(self):
        user = self.request.user
        qs = FPOMembership.objects.select_related("fpo", "farmer__user").order_by("created_at")
        if access.is_admin(user):
            return access.confine(
                user, qs, "farmer__user__is_demo_data", "fpo__admin__is_demo_data"
            )
        if user.role_code == RoleCode.FPO:
            return qs.filter(fpo__admin=user)
        if user.role_code == RoleCode.FARMER:
            return qs.filter(farmer__user=user)
        return qs.none()

    def perform_create(self, serializer):
        fpo = FPO.objects.filter(admin=self.request.user).first()
        if fpo is None:
            raise ValidationError({"detail": "Register your FPO first."})
        username = pin.normalize_username(serializer.validated_data["farmer_username"])
        farmer = FarmerProfile.objects.filter(user__username=username).first()
        if farmer is None:
            raise NotFound("No farmer is registered with this username.")
        try:
            with transaction.atomic():
                m = FPOMembership.objects.create(fpo=fpo, farmer=farmer)
                self._log(m, "invited", self.request.user)
                notify_users(
                    "fpo.invited", [farmer.user], source_module="core", link_id=m.pk,
                    params={"fpo": fpo.name},
                )  # fmt: skip
        except IntegrityError as exc:
            raise ValidationError({"detail": "This farmer is already invited."}) from exc
        serializer.instance = m

    @staticmethod
    def _log(membership, action_name, actor):
        MembershipConsentLog.objects.create(
            membership=membership, action=action_name, scope=membership.scope, actor=actor
        )

    @extend_schema(request=ConsentGrantSerializer, responses=MembershipSerializer)
    @action(detail=True, methods=["post"], url_path="grant-consent")
    def grant_consent(self, request, pk=None):
        s = ConsentGrantSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        with transaction.atomic():
            m = get_object_or_404(
                self.get_queryset().select_for_update(of=("self",)), pk=self.kwargs["pk"]
            )
            m.scope = s.validated_data["scope"]
            m.consent_granted = True
            m.consent_granted_at = timezone.now()
            m.consent_revoked_at = None
            m.save()
            self._log(m, "granted", request.user)
            notify_users(
                "fpo.consent_granted", [m.fpo.admin], source_module="core", link_id=m.pk,
                params={"actor": request.user.name or request.user.username},
            )  # fmt: skip
        return Response(self.get_serializer(m).data)

    @extend_schema(request=None, responses=MembershipSerializer)
    @action(detail=True, methods=["post"], url_path="revoke-consent")
    def revoke_consent(self, request, pk=None):
        with transaction.atomic():
            m = get_object_or_404(
                self.get_queryset().select_for_update(of=("self",)), pk=self.kwargs["pk"]
            )
            if not m.consent_granted:
                return Response(
                    {"detail": "Consent is not active."}, status=status.HTTP_409_CONFLICT
                )
            m.consent_granted = False
            m.consent_revoked_at = timezone.now()
            m.save()
            self._log(m, "revoked", request.user)
            notify_users(
                "fpo.consent_revoked", [m.fpo.admin], source_module="core", link_id=m.pk,
                params={"actor": request.user.name or request.user.username},
            )  # fmt: skip
        return Response(self.get_serializer(m).data)

    @extend_schema(responses=ConsentLogSerializer(many=True))
    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        m = self.get_object()
        return Response(ConsentLogSerializer(m.log.all(), many=True).data)


# ---- documents ---------------------------------------------------------------------------

_MAGIC = {
    "application/pdf": (b"%PDF",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG",),
}
DOWNLOAD_SALT = "core.document.download"


class DocumentViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Metadata only. File bytes are reachable solely through a signed, short-lived URL."""

    serializer_class = DocumentSerializer

    def get_permissions(self):
        if self.action in ("create", "destroy"):
            return [IsAuthenticated(), roles_required(RoleCode.FARMER)()]
        return [IsAuthenticated(), roles_required(RoleCode.FARMER, RoleCode.PLATFORM_ADMIN)()]

    def get_queryset(self):
        user = self.request.user
        qs = Document.objects.select_related("owner__user").order_by("-created_at")
        if access.is_admin(user):
            if self.action == "signed_url":
                return qs  # a demo admin gets an explicit 403 there, not a 404
            return access.confine(user, qs, "owner__user__is_demo_data")
        return qs.filter(owner__user=user)

    @idempotent
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        f = serializer.validated_data["file"]
        ctype = getattr(f, "content_type", "")
        head = f.read(8)
        f.seek(0)
        if ctype not in _MAGIC or not any(head.startswith(m) for m in _MAGIC[ctype]):
            raise ValidationError({"file": "Only PDF, JPEG or PNG files are accepted."})
        if f.size > settings.DOCUMENT_MAX_BYTES:
            raise ValidationError({"file": "File is too large."})
        serializer.save(
            owner=self.request.user.farmer_profile,
            original_name=f.name[:255],
            content_type=ctype,
            size_bytes=f.size,
        )

    @extend_schema(
        parameters=[OpenApiParameter("reason", str, description="Required for admins")],
        responses={200: None},
    )
    @action(detail=True, methods=["get"], url_path="signed-url")
    def signed_url(self, request, pk=None):
        doc = self.get_object()
        if access.is_admin(request.user):
            if request.user.is_demo_data and not doc.owner.user.is_demo_data:
                # A demo admin signs in with the shared demo PIN, so it never reaches real people.
                raise PermissionDenied("A demo admin can only open demo documents.")
            reason = request.query_params.get("reason", "")
            if reason not in dict(AuditLog.REASONS):
                raise ValidationError({"reason": "A valid reason code is required."})
            with transaction.atomic():
                audit(request.user, "document.read", "Document", doc.id, reason_code=reason)
                # The farmer learns that it happened, never why: no reason text goes in.
                if doc.owner.user_id != request.user.id:
                    notify_users(
                        "document.read_by_admin", [doc.owner.user_id], source_module="core",
                        link_id=doc.id, params={"doc_type": doc.doc_type},
                    )  # fmt: skip
        token = signing.dumps({"d": str(doc.id), "u": str(request.user.id)}, salt=DOWNLOAD_SALT)
        url = reverse("document-download") + f"?token={token}"
        return Response({"url": url, "expires_in": settings.DOCUMENT_URL_TTL_SECONDS})


class DocumentDownloadView(APIView):
    """The signed token is the credential: browsers cannot attach a bearer header to a link."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    @extend_schema(parameters=[OpenApiParameter("token", str)], responses={200: None})
    def get(self, request):
        token = request.query_params.get("token", "")
        try:
            data = signing.loads(
                token, salt=DOWNLOAD_SALT, max_age=settings.DOCUMENT_URL_TTL_SECONDS
            )
            doc = Document.objects.get(pk=data["d"])
        except (signing.BadSignature, Document.DoesNotExist, KeyError) as exc:
            raise PermissionDenied("Link is invalid or has expired.") from exc
        resp = FileResponse(doc.file.open("rb"), content_type=doc.content_type, as_attachment=True,
                            filename=doc.original_name)  # fmt: skip
        resp["Cache-Control"] = "private, no-store"
        return resp


# ---- notifications -----------------------------------------------------------------------


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """The bell. Own notifications only: another user's id is a 404, not a 403."""

    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)

    def _unread(self) -> int:
        return self.get_queryset().filter(read_at__isnull=True).count()

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data["unread_count"] = self._unread()
        return response

    @extend_schema(responses={200: None})
    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        """What the 30-second poll calls: one number, nothing else."""
        response = Response({"unread_count": self._unread()})
        response["Cache-Control"] = "no-store"
        return response

    @extend_schema(request=None, responses=NotificationSerializer)
    @action(detail=True, methods=["post"], url_path="read")
    def read(self, request, pk=None):
        """Idempotent: reading twice, or retrying after a dropped connection, changes nothing."""
        n = self.get_object()
        if n.read_at is None:
            n.read_at = timezone.now()
            n.save(update_fields=["read_at", "updated_at"])
        return Response(self.get_serializer(n).data)

    @extend_schema(request=None, responses={200: None})
    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        now = timezone.now()
        updated = (
            self.get_queryset().filter(read_at__isnull=True).update(read_at=now, updated_at=now)
        )
        return Response({"marked": updated, "unread_count": self._unread()})


class HealthView(APIView):
    """Liveness and readiness for a load balancer, in one unauthenticated endpoint.

    It touches the database and the cache rather than returning a bare 200, because a process
    that is up but cannot reach either is not ready to take traffic. Throttling is disabled: a
    balancer polls this every few seconds and must never be rate-limited away.
    """

    permission_classes = [AllowAny]
    authentication_classes: list = []
    throttle_classes: list = []

    @extend_schema(responses={200: None, 503: None})
    def get(self, request):
        checks = {}
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            checks["database"] = "ok"
        except Exception as exc:  # pragma: no cover - only on a broken deployment
            checks["database"] = f"error: {exc.__class__.__name__}"
        try:
            cache.set("healthz", "1", 5)
            checks["cache"] = "ok" if cache.get("healthz") == "1" else "error: readback failed"
        except Exception as exc:  # pragma: no cover
            checks["cache"] = f"error: {exc.__class__.__name__}"

        healthy = all(v == "ok" for v in checks.values())
        code = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response({"status": "ok" if healthy else "degraded", "checks": checks}, status=code)
