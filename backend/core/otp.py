"""Phone + OTP. Delivery is an interface; the only shipped implementations log or capture.

Shipped implementations: console (dev, prints the code), in-memory (tests) and SmsGatewayOTPBackend,
which sends through the open-source "SMS Gateway for Android" app running on a phone with a SIM
(local server mode: no vendor account, the message goes over your own SIM and plan). To add a paid
provider later, implement OTPBackend.send and point settings.OTP_BACKEND at it.
"""

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import urllib.error
import urllib.request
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


class OTPDeliveryError(Exception):
    """The code could not be handed to the SMS channel. Never carries the code itself."""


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


class SmsGatewayOTPBackend(OTPBackend):
    """Send the code through an Android phone running SMS Gateway for Android (local server mode).

    Settings: SMS_GATEWAY_URL (e.g. http://192.168.1.50:8080/message), SMS_GATEWAY_USER,
    SMS_GATEWAY_PASSWORD, SMS_GATEWAY_TIMEOUT. The phone must be on, online and reachable from the
    server. Stdlib only, so there is no new dependency. The code is never logged and never put in
    an exception message; a failure raises OTPDeliveryError and the caller tells the user to retry.
    """

    def send(self, phone: str, code: str) -> None:
        url = settings.SMS_GATEWAY_URL
        user, password = settings.SMS_GATEWAY_USER, settings.SMS_GATEWAY_PASSWORD
        if not (url and user and password):
            raise OTPDeliveryError("SMS gateway is not configured")
        minutes = max(1, settings.OTP_TTL_SECONDS // 60)
        body = json.dumps(
            {
                "textMessage": {
                    "text": f"{code} is your AGROVERSE login code. "
                    f"It is valid for {minutes} minutes. Do not share it."
                },
                "phoneNumbers": [phone],
            }
        ).encode()
        token = base64.b64encode(f"{user}:{password}".encode()).decode()
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Basic {token}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=settings.SMS_GATEWAY_TIMEOUT) as resp:
                if not 200 <= resp.status < 300:
                    raise OTPDeliveryError(f"SMS gateway answered HTTP {resp.status}")
        except urllib.error.HTTPError as exc:
            raise OTPDeliveryError(f"SMS gateway answered HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OTPDeliveryError(f"SMS gateway unreachable: {type(exc).__name__}") from None
        logger.info("OTP for %s handed to the SMS gateway", phone)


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
    challenge = OTPChallenge.objects.create(
        phone=phone,
        code_hash=_hash(phone, code),
        expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS),
    )
    try:
        import_string(settings.OTP_BACKEND)().send(phone, code)
    except OTPDeliveryError as exc:
        # A code nobody received must not count against the farmer's hourly limit or stay valid.
        challenge.delete()
        # The reason an operator needs (wrong password, phone unreachable, not configured). The
        # exception text never contains the code; the phone is a login identifier already in the DB.
        logger.warning("OTP delivery failed for %s: %s", phone, exc)
        raise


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
