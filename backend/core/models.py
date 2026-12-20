import uuid

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.contrib.gis.db import models as gis
from django.core.files.storage import FileSystemStorage
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

from .phone import DB_REGEX


class BaseModel(models.Model):
    """UUID pk, timestamps and the demo-data flag. Every model in the platform extends this."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_demo_data = models.BooleanField(default=False, db_index=True)

    class Meta:
        abstract = True


class Role(BaseModel):
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=80)
    self_service = models.BooleanField(default=False)

    def __str__(self):
        return self.code


class Unit(BaseModel):
    code = models.CharField(max_length=16, unique=True)
    name = models.CharField(max_length=40)
    dimension = models.CharField(max_length=16)
    to_base = models.DecimalField(max_digits=18, decimal_places=6)

    def __str__(self):
        return self.code


class UserManager(BaseUserManager):
    use_in_migrations = True

    def get_queryset(self):
        return super().get_queryset().select_related("role")

    def create_user(self, phone, role_code, name="", **extra):
        role = Role.objects.get(code=role_code)
        user = self.model(phone=phone, role=role, name=name, **extra)
        user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra):
        user = self.create_user(phone, "platform_admin", is_staff=True, is_superuser=True, **extra)
        if password:
            user.set_password(password)
            user.save(update_fields=["password"])
        return user


class User(AbstractBaseUser, PermissionsMixin, BaseModel):
    LANGUAGES = [("en", "English"), ("hi", "Hindi"), ("mr", "Marathi")]

    # Optional: accounts are made with a username and PIN, no phone. Kept for older accounts, demo
    # data and createsuperuser; nothing in the app asks for it or sends a message to it.
    phone = models.CharField(max_length=13, unique=True, null=True, blank=True)
    name = models.CharField(max_length=120, blank=True)
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="users")
    preferred_language = models.CharField(max_length=2, choices=LANGUAGES, default="en")
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    # Sign-in is username + 6 digit PIN, with no phone and no SMS. A forgotten PIN is reset by a
    # platform admin. The PIN lives in `password`, hashed by Django's hashers, never raw.
    # Any characters are allowed (no format rules); stored trimmed and lower-case, so "Raj" and
    # "raj" are one name and the plain unique index is enough.
    # NULL for accounts that have not chosen one yet (PostgreSQL allows many NULLs under UNIQUE).
    username = models.CharField(max_length=40, unique=True, null=True, blank=True)
    failed_pin_attempts = models.PositiveSmallIntegerField(default=0)
    pin_locked_until = models.DateTimeField(null=True, blank=True)
    # Set when an admin has issued a temporary PIN; the person must choose their own at once.
    must_change_pin = models.BooleanField(default=False)

    objects = UserManager()
    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS: list[str] = []

    @property
    def role_code(self) -> str:
        return self.role.code

    def __str__(self):
        return self.username or self.phone or str(self.pk)


class Address(BaseModel):
    line1 = models.CharField(max_length=200, blank=True)
    village = models.CharField(max_length=100, blank=True)
    taluka = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, default="Maharashtra")
    pincode = models.CharField(
        max_length=6, blank=True, validators=[RegexValidator(r"^\d{6}$", "Enter a 6 digit pincode")]
    )
    location = gis.PointField(geography=True, srid=4326, null=True, blank=True)


class FarmerProfile(BaseModel):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="farmer_profile")
    village = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    land_area = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    land_area_unit = models.ForeignKey(Unit, on_delete=models.PROTECT, null=True, blank=True)
    # Owned area and operational holding are different quantities and the schemes test the second.
    # Operational holding = owned + leased in - leased out (Agriculture Census size classes, PIB
    # Release ID 2085181). Owned area decides the size test in neither direction: land leased out
    # can put an owner of 3 ha below a threshold, and land leased in can put an owner of 1 ha above
    # it. Optional, because most farmers will not fill it in; absent, size rules answer UNKNOWN.
    operational_area = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    operational_area_unit = models.ForeignKey(
        Unit, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # Optional, for buyers to pay the farmer directly after an order is confirmed. Never used to
    # sign in, never sent an SMS, and never in a response to a buyer before confirmation.
    contact_phone = models.CharField(max_length=10, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(contact_phone="") | Q(contact_phone__regex=DB_REGEX),
                name="farmerprofile_contact_phone_mobile",
            ),
            models.CheckConstraint(
                condition=(Q(land_area__isnull=True) & Q(land_area_unit__isnull=True))
                | (Q(land_area__isnull=False) & Q(land_area_unit__isnull=False)),
                name="farmerprofile_area_has_unit",
            ),
            models.CheckConstraint(
                condition=Q(land_area__isnull=True) | Q(land_area__gte=0),
                name="farmerprofile_area_nonneg",
            ),
            models.CheckConstraint(
                condition=(Q(operational_area__isnull=True) & Q(operational_area_unit__isnull=True))
                | (Q(operational_area__isnull=False) & Q(operational_area_unit__isnull=False)),
                name="farmerprofile_operational_area_has_unit",
            ),
            models.CheckConstraint(
                condition=Q(operational_area__isnull=True) | Q(operational_area__gte=0),
                name="farmerprofile_operational_area_nonneg",
            ),
        ]


class Farm(BaseModel):
    owner = models.ForeignKey(FarmerProfile, on_delete=models.CASCADE, related_name="farms")
    name = models.CharField(max_length=120)
    location = gis.PointField(geography=True, srid=4326)
    boundary = gis.PolygonField(geography=True, srid=4326, null=True, blank=True)
    area = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    area_unit = models.ForeignKey(Unit, on_delete=models.PROTECT, null=True, blank=True)
    irrigation_source = models.CharField(max_length=60, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(Q(area__isnull=True) & Q(area_unit__isnull=True))
                | (Q(area__isnull=False) & Q(area_unit__isnull=False)),
                name="farm_area_has_unit",
            ),
            models.CheckConstraint(
                condition=Q(area__isnull=True) | Q(area__gt=0), name="farm_area_positive"
            ),
        ]


class FPO(BaseModel):
    name = models.CharField(max_length=160)
    registration_number = models.CharField(max_length=60, unique=True)
    admin = models.ForeignKey(User, on_delete=models.PROTECT, related_name="managed_fpos")
    address = models.ForeignKey(Address, on_delete=models.SET_NULL, null=True, blank=True)
    location = gis.PointField(geography=True, srid=4326, null=True, blank=True)


class FPOMembership(BaseModel):
    """A farmer's relationship with an FPO. The FPO sees nothing until the farmer consents."""

    SCOPE_READ = "read"
    SCOPE_MANAGE = "manage"
    SCOPES = [(SCOPE_READ, "Read farms"), (SCOPE_MANAGE, "Read and manage farms")]

    fpo = models.ForeignKey(FPO, on_delete=models.CASCADE, related_name="memberships")
    farmer = models.ForeignKey(FarmerProfile, on_delete=models.CASCADE, related_name="memberships")
    scope = models.CharField(max_length=10, choices=SCOPES, default=SCOPE_READ)
    consent_granted = models.BooleanField(default=False)
    consent_granted_at = models.DateTimeField(null=True, blank=True)
    consent_revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["fpo", "farmer"], name="fpomembership_unique_pair"),
            models.CheckConstraint(
                condition=Q(consent_granted=False) | Q(consent_granted_at__isnull=False),
                name="fpomembership_consent_has_timestamp",
            ),
        ]


class MembershipConsentLog(BaseModel):
    """Append-only history. Revoking consent never deletes anything."""

    ACTIONS = [("invited", "Invited"), ("granted", "Granted"), ("revoked", "Revoked")]

    membership = models.ForeignKey(FPOMembership, on_delete=models.CASCADE, related_name="log")
    action = models.CharField(max_length=10, choices=ACTIONS)
    scope = models.CharField(max_length=10, choices=FPOMembership.SCOPES)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)

    class Meta:
        ordering = ["created_at"]


def private_storage():
    # No base_url: files have no public URL. They are streamed after a signed-token check.
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


class Document(BaseModel):
    TYPES = [
        ("land_record", "Land record (7/12)"),
        ("id_proof", "Identity proof"),
        ("bank_proof", "Bank proof"),
        ("other", "Other"),
    ]

    owner = models.ForeignKey(FarmerProfile, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(max_length=20, choices=TYPES)
    file = models.FileField(storage=private_storage, upload_to="farmer_documents/%Y/%m/")
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size_bytes = models.PositiveIntegerField()


class Notification(BaseModel):
    """An in-app notice. It stores a kind code and parameters, never finished text, so each
    person reads it in their own language. Rows are made only by the outbox handler in
    `core.notifications`; `source_event` plus the recipient is unique, so a retried event cannot
    make a second one."""

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=60)
    params = models.JSONField(default=dict, blank=True)
    link_type = models.CharField(max_length=30, blank=True)
    link_id = models.UUIDField(null=True, blank=True)
    source_event = models.UUIDField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["recipient", "created_at"],
                name="notif_unread_idx",
                condition=Q(read_at__isnull=True),
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["source_event", "recipient"],
                condition=Q(source_event__isnull=False),
                name="notification_once_per_event",
            ),
        ]


class AuditLog(BaseModel):
    REASONS = [
        ("KYC_REVIEW", "Identity / KYC review"),
        ("DISPUTE", "Dispute resolution"),
        ("SCHEME_VERIFICATION", "Scheme eligibility verification"),
        ("SUPPORT_REQUEST", "User support request"),
    ]

    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")
    action = models.CharField(max_length=60)
    reason_code = models.CharField(max_length=30, choices=REASONS, blank=True)
    target_type = models.CharField(max_length=60)
    target_id = models.UUIDField()
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["target_type", "target_id"])]


class IdempotencyRecord(BaseModel):
    """The stored answer to a mutating request that carried an `Idempotency-Key` header.

    A retry with the same key (same user, same path) gets the original response back instead of
    doing the work twice. See core/idempotency.py."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=80)
    path = models.CharField(max_length=200)
    status_code = models.PositiveSmallIntegerField(null=True)
    body = models.JSONField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "key", "path"], name="idempotency_unique_key")
        ]


class Payable(BaseModel):
    """Something that can be paid for in instalments: an order or a booking.

    This is the shared ledger header. `total_amount` is the amount due; `amount_paid` is the sum of
    the payment records declared against it, and is maintained ONLY by a database trigger on
    `core_payment` (never written by application code). Invariant, enforced in PostgreSQL:
    amount_paid <= total_amount. Records of cash or UPI settled offline; no gateway."""

    ORDER, BOOKING = "order", "booking"
    KINDS = [(ORDER, "Order"), (BOOKING, "Booking")]

    kind = models.CharField(max_length=10, choices=KINDS)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(total_amount__gte=0), name="payable_total_nonneg"),
            models.CheckConstraint(condition=Q(amount_paid__gte=0), name="payable_paid_nonneg"),
            models.CheckConstraint(
                condition=Q(amount_paid__lte=models.F("total_amount")), name="payable_not_overpaid"
            ),
        ]


class Payment(BaseModel):
    """One instalment, declared by the payer and acknowledged by the payee."""

    METHODS = [
        ("upi", "UPI"), ("cash", "Cash"), ("bank", "Bank transfer"),
        ("direct", "Paid directly"),
    ]  # fmt: skip
    # What a client may declare. "direct" is only ever written by the server, for an advance.
    DECLARABLE_METHODS = [m for m in METHODS if m[0] != "direct"]

    payable = models.ForeignKey(Payable, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=10, choices=METHODS)
    upi_reference = models.CharField(max_length=60, blank=True)
    declared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    acknowledged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # The farmer-confirmed advance for an order. At most one per payable, enforced by the database.
    is_advance = models.BooleanField(default=False, db_default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["payable"], condition=Q(is_advance=True), name="payment_one_advance"
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="payment_amount_positive"),
            models.CheckConstraint(
                condition=~Q(method="upi") | ~Q(upi_reference=""), name="payment_upi_has_reference"
            ),
        ]
