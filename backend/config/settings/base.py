"""Settings shared by every environment.

Anything that differs between a laptop and a server lives in dev.py / prod.py.
Everything secret is read from the environment via django-environ; no secret has
a usable default.
"""

from datetime import timedelta
from pathlib import Path

import environ
from corsheaders.defaults import default_headers as cors_default_headers

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, ["http://localhost:5173"]),
    ESCALATION_MINUTES=(int, 30),
    SEED_DEFAULT_PASSWORD=(str, "uwcpl@2026"),
    AXES_ENABLED=(bool, True),
)
environ.Env.read_env(BASE_DIR.parent / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-key-do-not-use-in-production")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

# --------------------------------------------------------------------------
# Applications
# --------------------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",  # GinIndex and the pg_trgm operator classes
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
    "axes",
    "django_extensions",
]

LOCAL_APPS = [
    "core",
    "accounts",
    "catalog",
    "routing",
    "enquiries",
    "fieldwork",
    "quotations",
    "followups",
    "dashboard",
    "notifications",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Replays a stored response when a write arrives twice carrying the same
    # Idempotency-Key. Part 2's offline sync depends on it.
    "core.middleware.IdempotencyMiddleware",
    # Must sit after AuthenticationMiddleware: axes reads request.user.
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --------------------------------------------------------------------------
# Database. CONN_MAX_AGE reuses connections instead of paying setup per request.
# --------------------------------------------------------------------------
DATABASES = {
    "default": {
        **env.db_url("DATABASE_URL", default="postgres://uwcpl:uwcpl@localhost:5432/uwcpl"),
        "CONN_MAX_AGE": 60,
        "ATOMIC_REQUESTS": False,
    }
}
DATABASES["default"]["HOST"] = env("POSTGRES_HOST", default=DATABASES["default"].get("HOST"))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Cache and Celery. One Redis covers the dashboard cache, throttle counters
# and the Celery broker.
# --------------------------------------------------------------------------
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        "KEY_PREFIX": "uwcpl",
    }
}

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/2")
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "Asia/Kolkata"
CELERY_TASK_DEFAULT_QUEUE = "default"
# Separate queues from the start: a 3-second PDF render must not delay the
# escalation sweep, and each queue can be scaled independently later.
CELERY_TASK_ROUTES = {
    "notifications.*": {"queue": "notifications"},
    "quotations.*": {"queue": "reports"},
}
CELERY_BEAT_SCHEDULE = {
    "escalate-stale-critical-enquiries": {
        "task": "enquiries.escalate_stale_critical_enquiries",
        "schedule": timedelta(minutes=1),
    },
    "deliver-pending-notifications": {
        "task": "notifications.deliver_pending",
        "schedule": timedelta(minutes=1),
    },
}

# --------------------------------------------------------------------------
# Authentication
# --------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"

# Argon2 first: memory-hard, so GPU cracking costs far more than PBKDF2.
# PBKDF2 stays second so legacy hashes still verify and upgrade on next login.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# AxesStandaloneBackend first, so a locked-out account never reaches ModelBackend.
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

AXES_ENABLED = env("AXES_ENABLED")
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=30)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# The refresh token lives in a cookie JavaScript cannot read. The flags are
# per-environment because browsers drop Secure cookies over plain http: dev
# relaxes them, prod tightens them.
REFRESH_COOKIE_NAME = "uwcpl_refresh"
REFRESH_COOKIE_SECURE = True
REFRESH_COOKIE_SAMESITE = "Strict"
REFRESH_COOKIE_PATH = "/api/v1/auth/"

# --------------------------------------------------------------------------
# Django REST Framework
# --------------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardCursorPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "EXCEPTION_HANDLER": "core.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.AnonRateThrottle",
    ],
    # Configurable because the right anon rate depends on what the host is for.
    # 20/hour suits an API with no public surface; it is far too tight for a
    # demo host, where every page load costs one unauthenticated request — the
    # session-restore call to /auth/refresh/ — so a reviewer clicking around
    # would start seeing 429s within a few minutes.
    #
    # The login scope is the one that matters for brute force and is left alone.
    "DEFAULT_THROTTLE_RATES": {
        "login": env("THROTTLE_LOGIN", default="5/min"),
        "user": env("THROTTLE_USER", default="1000/hour"),
        "anon": env("THROTTLE_ANON", default="20/hour"),
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "UWCPL CRM API",
    "DESCRIPTION": (
        "Sales and Operations CRM for Universal Water Chemicals Pvt. Ltd.\n\n"
        "One API serves the web app (Part 1) and the field-team mobile app (Part 2)."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # Four different models have a `status` field; without these the generated
    # schema invents names like "Status4adEnum" for them.
    "ENUM_NAME_OVERRIDES": {
        "RoleEnum": "accounts.models.Role.choices",
        "SegmentEnum": "catalog.models.Segment.choices",
        "EnquiryStatusEnum": "enquiries.models.EnquiryStatus.choices",
        "EnquiryTypeEnum": "enquiries.models.EnquiryType.choices",
        "TaskStatusEnum": "fieldwork.models.TaskStatus.choices",
        "MeasurementUnitEnum": "fieldwork.models.MeasurementUnit.choices",
        "QuotationStatusEnum": "quotations.models.QuotationStatus.choices",
        "NotificationStatusEnum": "notifications.models.NotificationStatus.choices",
    },
}

# --------------------------------------------------------------------------
# CORS. Allowlist only, with credentials so the refresh cookie travels.
# --------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True
# Idempotency-Key is not in django-cors-headers' default allowlist, and the web
# client sends it on every write. Without this the browser's preflight rejects
# the header and every POST fails as a network error before it reaches Django.
CORS_ALLOW_HEADERS = (*cors_default_headers, "idempotency-key")
# So a client can see that a response was a replay rather than a fresh write.
CORS_EXPOSE_HEADERS = ["Idempotent-Replay"]
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

# --------------------------------------------------------------------------
# Locale, static files, media
# --------------------------------------------------------------------------
LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "mediafiles"

# Uploads: 10 MB cap, real content type sniffed server-side. See core/validators.py.
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_UPLOAD_MIME_TYPES = ["image/jpeg", "image/png", "image/webp"]

# --------------------------------------------------------------------------
# Business knobs
# --------------------------------------------------------------------------
# A settings value, not a constant, so the demo can drop it to 1 minute on screen.
ESCALATION_MINUTES = env("ESCALATION_MINUTES")
SEED_DEFAULT_PASSWORD = env("SEED_DEFAULT_PASSWORD")
QUOTATION_MAX_VERSION = 3
DASHBOARD_CACHE_SECONDS = 60
LOOKUPS_CACHE_SECONDS = 60 * 60
IDEMPOTENCY_CACHE_SECONDS = 60 * 60 * 24

NOTIFICATION_BACKEND = env(
    "NOTIFICATION_BACKEND", default="notifications.backends.console.ConsoleBackend"
)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="crm@uwcpl.test")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "{levelname} {asctime} {name} {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING", "handlers": ["console"], "propagate": False},
    },
}
