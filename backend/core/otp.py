"""Phone + OTP. Delivery is an interface; the only shipped implementations log or capture.

No SMS provider is wired (that would need a vendor account). To add one later, implement
OTPBackend.send and point settings.OTP_BACKEND at it.
"""

import hashlib
import hmac
import logging
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from .models import OTPChallenge

logger = logging.getLogger(__name__)

_PHONE_RE = re.compile(r"^(?:\+?91)?([6-9]\d{9})$")


class OTPError(Exception):
    pass


def normalize_phone(raw: str) -> str:
    cleaned = re.sub(r"[\s-]", "", raw or "")
    m = _PHONE_RE.match(cleaned)
    if not m:
        raise OTPError("Enter a valid 10 digit Indian mobile number.")
    return "+91" + m.group(1)


class OTPBackend:
    def send(self, phone: str, code: str) -> None:
        raise NotImplementedError


class ConsoleOTPBackend(OTPBackend):
    def send(self, phone: str, code: str) -> None:
        print(f"[AGROVERSE OTP] {phone}: {code}", flush=True)
        logger.info("OTP for %s written to console", phone)


class LocMemOTPBackend(OTPBackend):
    """Captures codes in memory so tests can read them."""

    outbox: list[tuple[str, str]] = []

    def send(self, phone: str, code: str) -> None:
        self.outbox.append((phone, code))


def _hash(phone: str, code: str) -> str:
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, f"{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def issue_otp(phone: str) -> None:
    now = timezone.now()
    recent = OTPChallenge.objects.filter(phone=phone, created_at__gte=now - timedelta(hours=1))
    if recent.count() >= settings.OTP_MAX_PER_HOUR:
        raise OTPError("Too many codes requested. Try again later.")
    code = f"{secrets.randbelow(10**6):06d}"
    OTPChallenge.objects.create(
        phone=phone,
        code_hash=_hash(phone, code),
        expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS),
    )
    import_string(settings.OTP_BACKEND)().send(phone, code)


def verify_otp(phone: str, code: str) -> None:
    """Consume the latest live challenge or raise OTPError. Single use.

    The attempt counter must commit even when verification fails, so the error is raised
    only after the transaction block has exited. Do not call this inside a transaction that
    you intend to roll back on failure.
    """
    now = timezone.now()
    error = None
    with transaction.atomic():
        challenge = (
            OTPChallenge.objects.select_for_update()
            .filter(phone=phone, consumed_at__isnull=True, expires_at__gt=now)
            .order_by("-created_at")
            .first()
        )
        if challenge is None:
            error = "Code expired or not requested."
        elif challenge.attempts >= settings.OTP_MAX_ATTEMPTS:
            error = "Too many wrong attempts. Request a new code."
        elif not hmac.compare_digest(challenge.code_hash, _hash(phone, code or "")):
            challenge.attempts += 1
            challenge.save(update_fields=["attempts"])
            error = "Incorrect code."
        else:
            challenge.consumed_at = now
            challenge.save(update_fields=["consumed_at"])
    if error:
        raise OTPError(error)
