import tempfile

from .dev import *  # noqa: F403

OTP_BACKEND = "core.otp.LocMemOTPBackend"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
PRIVATE_MEDIA_ROOT = tempfile.mkdtemp(prefix="agroverse-test-media-")
CELERY_TASK_ALWAYS_EAGER = True
