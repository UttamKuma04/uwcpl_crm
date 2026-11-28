"""Test settings.

Still PostgreSQL: the Enquiry ID counter uses `INSERT ... ON CONFLICT ... RETURNING`
and the schema uses pg_trgm and a partial index, so SQLite would not be testing
the system that ships.
"""

from config.settings.base import *  # noqa: F403
from config.settings.base import REST_FRAMEWORK, env

DEBUG = False
ALLOWED_HOSTS = ["*", "testserver"]

# Fast, deterministic hashing. Argon2 is the point in production but it makes
# every factory-created user cost ~100 ms.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Throttling and lockouts are stateful and would make the RBAC matrix test
# (6 roles x every endpoint, well past 5 requests/min) flaky. Both are covered
# by their own settings assertions instead.
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}
AXES_ENABLED = False

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "test-cache",
    }
}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# `pytest` run on the host (outside Docker) still talks to the composed db.
DATABASES["default"]["HOST"] = env("POSTGRES_HOST", default="localhost")  # noqa: F405
DATABASES["default"]["CONN_MAX_AGE"] = 0  # noqa: F405

REFRESH_COOKIE_SECURE = False
REFRESH_COOKIE_SAMESITE = "Lax"
