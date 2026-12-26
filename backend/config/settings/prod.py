"""Production settings.

This module refuses to start on a misconfiguration rather than starting insecurely. Django's own
`manage.py check --deploy` warns about these; a warning on a server nobody reads is not a control,
so the ones that matter are enforced here and the CI pipeline runs `check --deploy` with
`--fail-level WARNING`.

What must be in the environment before this will boot:
  DJANGO_SECRET_KEY        50+ characters, random, never the dev default
  DJANGO_ALLOWED_HOSTS     the real hostnames, comma separated. No wildcard.
  CACHE_URL                Valkey. Throttling counts here; a per-process cache would give every
                           worker its own tally and multiply every rate limit by the worker count.
  DATABASE_URL or the POSTGRES_* pair
See docs/DEPLOYMENT.md.
"""

from .base import *  # noqa: F403
from .base import BASE_DIR, env  # noqa: F401

DEBUG = False

# No default: a production process must not be able to start on the development key.
SECRET_KEY = env("DJANGO_SECRET_KEY")  # noqa: F405
if len(SECRET_KEY) < 50 or SECRET_KEY.startswith("insecure-"):
    raise RuntimeError(
        "DJANGO_SECRET_KEY must be at least 50 random characters and must not be the dev default. "
        'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(64))"'
    )

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")  # noqa: F405
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise RuntimeError("DJANGO_ALLOWED_HOSTS must name the real hosts; '*' is not accepted.")

# Django needs the scheme here, unlike ALLOWED_HOSTS.
CSRF_TRUSTED_ORIGINS = env.list(  # noqa: F405
    "DJANGO_CSRF_TRUSTED_ORIGINS", default=[f"https://{h}" for h in ALLOWED_HOSTS]
)

# --------------------------------------------------------------------------- transport security
# The app sits behind a TLS-terminating proxy, so Django learns the real scheme from this header.
# Only trust it when the proxy sets it on every request; an attacker who can set it otherwise
# turns every security decision below into a no-op.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)  # noqa: F405
# The health check is the one exception, and it is not optional. A load balancer, and Docker's
# own HEALTHCHECK, probe over plain HTTP from inside the network: redirected to HTTPS they get a
# 301, never a 200, and the service is marked unhealthy for ever and never receives traffic.
# This was caught by booting the real stack in CI, not by reading the settings.
SECURE_REDIRECT_EXEMPT = [r"^api/v1/healthz/$"]
# One year, with subdomains and preload. Start lower (e.g. 3600) on a new domain: HSTS cannot be
# taken back quickly, and a mistake locks users out of a host that cannot yet serve HTTPS.
SECURE_HSTS_SECONDS = env.int("DJANGO_HSTS_SECONDS", default=31536000)  # noqa: F405
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_SAMESITE = "Lax"

# --------------------------------------------------------------------------- API output
# JSON only. DRF's default also offers a browsable HTML page for every endpoint, which is a
# developer tool: on a public site it only shows strangers every route and its form fields.
REST_FRAMEWORK = {  # noqa: F405
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

# --------------------------------------------------------------------------- data layer
# Reuse connections: a farmer's phone opens many short requests and a fresh TCP + TLS handshake
# to PostgreSQL on each one is wasted latency on a 3G link.
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)  # noqa: F405
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True  # noqa: F405

if "locmem" in str(CACHES["default"]["BACKEND"]).lower():  # noqa: F405
    raise RuntimeError(
        "CACHE_URL must point at Valkey in production. With a per-process cache every worker "
        "keeps its own throttle tally, so the real rate limit is multiplied by the worker count."
    )

# --------------------------------------------------------------------------- static files
# WhiteNoise serves Django's own admin and DRF assets with far-future caching. The farmer-facing
# SPA is served by nginx from frontend/dist and never touches Django.
MIDDLEWARE.insert(  # noqa: F405
    MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,  # noqa: F405
    "whitenoise.middleware.WhiteNoiseMiddleware",
)
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# --------------------------------------------------------------------------- observability
# Structured lines on stdout: the container runtime collects them. No vendor SDK, by design.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{asctime} {levelname} {name} {process:d} {message}",
            "style": "{",
        }
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "root": {"handlers": ["console"], "level": env("DJANGO_LOG_LEVEL", default="INFO")},  # noqa: F405
    "loggers": {
        # Unhandled 500s, with tracebacks, on stdout rather than in an email nobody configured.
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}
# --------------------------------------------------------------------------- CORS
from corsheaders.defaults import default_headers

CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key")
CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS",
    default=["https://agroverse-beryl.vercel.app"],
)
