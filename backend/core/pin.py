"""Username + 6 digit PIN sign-in.

There is no phone number and no SMS. Sign-in is a username and a PIN, which is stored only as a
Django password hash. A forgotten PIN is reset by a platform admin (temporary_pin below).
A PIN has 10^6 values, so the lockout below is the real protection. It is applied under a row
lock so two parallel guesses cannot both slip through the counter.

Failures never say whether the username or the PIN was wrong, and an unknown username still pays
for one password hash so the two cases take about the same time.
"""

import functools
import hmac
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils import timezone

from .models import User

USERNAME_MAX = 40
PIN_RE = re.compile(r"^\d{6}$")


class PinError(Exception):
    """Wrong username or wrong PIN. Deliberately one error for both."""


class AccountLocked(Exception):
    def __init__(self, retry_after: int):
        super().__init__("locked")
        self.retry_after = retry_after


def normalize_username(raw: str) -> str:
    return " ".join((raw or "").split()).lower()


def username_problem(username: str) -> str | None:
    """No format rules: any text is a valid username. Only empty or absurdly long is refused;
    uniqueness is decided by the database."""
    if not username or len(username) > USERNAME_MAX:
        return "username_invalid"
    return None


def pin_problem(pin: str, phone: str = "") -> str | None:
    """An error code, or None. Rejects the PINs an attacker tries first."""
    if not PIN_RE.match(pin or ""):
        return "pin_invalid"
    if len(set(pin)) == 1:
        return "weak_pin"
    if pin in "0123456789" or pin in "9876543210":
        return "weak_pin"
    if pin[:3] * 2 == pin or pin[:2] * 3 == pin:
        return "weak_pin"
    national = re.sub(r"\D", "", phone or "")[-10:]
    if national and pin in national:
        return "weak_pin"
    return None


@functools.cache
def _dummy_hash() -> str:
    return make_password("not-a-real-pin")


def _pin_matches(user: User, pin: str) -> bool:
    if user.is_demo_data:
        # Demo accounts sign in with the shared demo PIN, and only while the switch is on.
        if not settings.DEMO_LOGIN_ENABLED:
            check_password(pin, _dummy_hash())
            return False
        return hmac.compare_digest(pin.encode(), settings.DEMO_LOGIN_PIN.encode())
    if not user.has_usable_password():
        check_password(pin, _dummy_hash())
        return False
    return check_password(pin, user.password)


def pin_login(username: str, pin: str) -> User:
    """Return the user, or raise PinError / AccountLocked.

    The failure counter must commit even though an error follows, so the exception is raised only
    after the transaction block has exited (otherwise the rollback would undo the count).
    """
    username = normalize_username(username)
    now = timezone.now()
    problem: Exception | None = None
    user: User | None = None
    with transaction.atomic():
        candidate = (
            User.objects.select_for_update(of=("self",))
            .filter(username=username, is_active=True)
            .first()
            if username
            else None
        )
        if candidate is None or candidate.is_staff or candidate.is_superuser:
            check_password(pin or "", _dummy_hash())
            problem = PinError()
        elif candidate.pin_locked_until and candidate.pin_locked_until > now:
            problem = AccountLocked(int((candidate.pin_locked_until - now).total_seconds()) + 1)
        else:
            if candidate.pin_locked_until:  # the lock has run out: start clean
                candidate.failed_pin_attempts = 0
                candidate.pin_locked_until = None
            if _pin_matches(candidate, pin or ""):
                candidate.failed_pin_attempts = 0
                candidate.pin_locked_until = None
                candidate.save(update_fields=["failed_pin_attempts", "pin_locked_until"])
                user = candidate
            else:
                candidate.failed_pin_attempts += 1
                problem = PinError()
                if candidate.failed_pin_attempts >= settings.PIN_MAX_FAILED:
                    candidate.failed_pin_attempts = 0
                    candidate.pin_locked_until = now + timedelta(minutes=settings.PIN_LOCK_MINUTES)
                    problem = AccountLocked(settings.PIN_LOCK_MINUTES * 60)
                candidate.save(update_fields=["failed_pin_attempts", "pin_locked_until"])
    if problem:
        raise problem
    assert user is not None
    return user


def set_pin(user: User, pin: str, *, must_change: bool = False) -> None:
    """Store the PIN hashed and clear any lockout. The caller has already proved who this is."""
    user.set_password(pin)
    user.failed_pin_attempts = 0
    user.pin_locked_until = None
    user.must_change_pin = must_change


def temporary_pin(phone: str = "") -> str:
    """A random 6 digit PIN that passes the same weak-PIN rules a person's own PIN must."""
    while True:
        candidate = f"{secrets.randbelow(10**6):06d}"
        if pin_problem(candidate, phone) is None:
            return candidate
