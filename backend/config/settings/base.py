"""Base settings. Environment is read with django-environ; see .env.example."""

import os
from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    environ.Env.read_env(_env_file)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-key-change-me-0123456789abcdef")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# Optional explicit GDAL/GEOS locations (used on Windows without a system install).
if env("GDAL_LIBRARY_PATH", default=""):
    GDAL_LIBRARY_PATH = env("GDAL_LIBRARY_PATH")
if env("GEOS_LIBRARY_PATH", default=""):
    GEOS_LIBRARY_PATH = env("GEOS_LIBRARY_PATH")

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "django.contrib.postgres",
]
THIRD_PARTY_APPS = [
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "drf_spectacular",
]
PLATFORM_APPS = ["core", "coordination"]
MODULE_APPS = ["kisanmandi", "khetisadhan", "fasalmitra", "avsheshsetu", "yojanamitra"]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + PLATFORM_APPS + MODULE_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": env("POSTGRES_DB", default="agroverse"),
        "USER": env("POSTGRES_USER", default="agroverse"),
        "PASSWORD": env("POSTGRES_PASSWORD", default="agroverse"),
        "HOST": env("POSTGRES_HOST", default="localhost"),
        "PORT": env("POSTGRES_PORT", default="5432"),
    }
}

AUTH_USER_MODEL = "core.User"
# Our models get UUID pks from core.models.BaseModel; this is for Django contrib models only.
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("hi", "Hindi"), ("mr", "Marathi")]
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Farmer documents live OUTSIDE any publicly served path. No MEDIA_URL on purpose:
# files are only reachable through signed, short-lived download tokens.
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", default=str(BASE_DIR / "private_media")))
DOCUMENT_URL_TTL_SECONDS = 120
DOCUMENT_MAX_BYTES = 5 * 1024 * 1024

REST_FRAMEWORK = {
    "EXCEPTION_HANDLER": "core.exceptions.exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    # Per-IP ceilings on account creation and PIN sign-in. The per-ACCOUNT lockout is in
    # core/pin.py; these limit what one source can do across MANY accounts (walking a list of
    # usernames).
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", default="60/min"),
        "user": env("THROTTLE_USER", default="600/min"),
        "register": env("THROTTLE_REGISTER", default="10/min"),
        "pin_login": env("THROTTLE_PIN_LOGIN", default="10/min"),
    },
}

# Throttling counts in the cache, so with the default per-process cache each worker keeps its own
# tally and the real limit is multiplied by the number of workers. Production must point
# CACHE_URL at Valkey; config/settings/prod.py refuses to start if it does not.
CACHES = {
    "default": env.cache_url(
        "CACHE_URL", default="locmemcache://agroverse-local"
    )  # redis://valkey:6379/1 in production
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "AUTH_HEADER_TYPES": ("Bearer",),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "AGROVERSE API",
    "DESCRIPTION": "Agricultural coordination platform.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Celery on Valkey (wire-compatible with the redis:// scheme).
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = None
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_BEAT_SCHEDULE = {
    "drain-coordination-outbox": {"task": "coordination.tasks.drain_outbox", "schedule": 10.0},
    # Read notifications older than 90 days are deleted once a day.
    "prune-read-notifications": {
        "task": "core.tasks.delete_old_read_notifications",
        "schedule": 86400.0,
    },
}
OUTBOX_BATCH_SIZE = 100
OUTBOX_MAX_ATTEMPTS = 5

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
}

# Username + PIN sign-in. A 6 digit PIN has only 10^6 values, so the lockout is what makes it safe.
PIN_MAX_FAILED = env.int("PIN_MAX_FAILED", default=5)
PIN_LOCK_MINUTES = env.int("PIN_LOCK_MINUTES", default=15)
# Evaluation helper, OFF unless switched on: demo accounts (is_demo_data) sign in with this shared
# PIN and no SMS. Real accounts never accept it. Never enable on a deployment with real farmers.
DEMO_LOGIN_ENABLED = env.bool("DEMO_LOGIN_ENABLED", default=False)
DEMO_LOGIN_PIN = env("DEMO_LOGIN_PIN", default="246810")
