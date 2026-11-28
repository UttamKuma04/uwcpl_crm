"""Production. `manage.py check --deploy` must be clean against this module."""

from config.settings.base import *  # noqa: F403
from config.settings.base import env

DEBUG = False
SECRET_KEY = env("DJANGO_SECRET_KEY")  # no default: fail loudly rather than ship a known key
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")

# HTTPS everywhere is the default and the only configuration that should ever
# face real users. It is a single switch rather than a constant because a demo
# host reached by bare IP has no certificate: with HTTPS forced, every request
# redirects to a port nothing is listening on, and every Secure cookie — the
# refresh token included — is dropped by the browser, so login would appear to
# succeed and then silently fail on reload.
#
# Setting DJANGO_HTTPS=False is therefore a deliberate, visible downgrade for a
# throwaway demo. `manage.py check --deploy` reports it and the container
# entrypoint warns on boot. Anything serving real data leaves it at the default.
HTTPS = env.bool("DJANGO_HTTPS", default=True)

SECURE_SSL_REDIRECT = HTTPS
SECURE_HSTS_SECONDS = 31536000 if HTTPS else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = HTTPS
SECURE_HSTS_PRELOAD = HTTPS
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = HTTPS
CSRF_COOKIE_SECURE = HTTPS
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"

REFRESH_COOKIE_SECURE = HTTPS
# Lax rather than Strict without TLS: the cookie is scoped to /api/v1/auth/ and
# SameSite still blocks cross-site POSTs either way.
REFRESH_COOKIE_SAMESITE = "Strict" if HTTPS else "Lax"

# Photos belong in a private bucket, served only through time-limited
# presigned URLs — never a public ACL.
AWS_STORAGE_BUCKET_NAME = env("AWS_STORAGE_BUCKET_NAME", default="")
AWS_S3_REGION_NAME = env("AWS_S3_REGION_NAME", default="ap-south-1")
AWS_DEFAULT_ACL = None
AWS_QUERYSTRING_AUTH = True
AWS_PRESIGNED_EXPIRY = 900

if AWS_STORAGE_BUCKET_NAME:
    STORAGES["default"] = {"BACKEND": "storages.backends.s3.S3Storage"}  # noqa: F405

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_USE_TLS = True
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
