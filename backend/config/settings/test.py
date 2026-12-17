import tempfile

from .dev import *  # noqa: F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
PRIVATE_MEDIA_ROOT = tempfile.mkdtemp(prefix="agroverse-test-media-")
CELERY_TASK_ALWAYS_EAGER = True

# Throttling stays ENABLED in tests - turning it off would mean the production path is never
# exercised - but the per-IP ceilings are raised out of the way, because every test shares one
# client address and would otherwise trip the register limit after ten requests. The limits
# themselves are proven in tests/test_throttling.py, which lowers them deliberately.
REST_FRAMEWORK = {  # noqa: F405
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        "anon": "10000/min",
        "user": "10000/min",
        "register": "10000/min",
        "pin_login": "10000/min",
    },
}
