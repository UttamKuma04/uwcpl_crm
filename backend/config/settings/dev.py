"""Local development. Everything insecure here is insecure on purpose."""

from config.settings.base import *  # noqa: F403
from config.settings.base import REST_FRAMEWORK

DEBUG = True
ALLOWED_HOSTS = ["*"]


# Browsers silently drop a Secure cookie over plain http, which would make
# login look broken on localhost. SameSite=Lax still blocks cross-site POSTs.
REFRESH_COOKIE_SECURE = False
REFRESH_COOKIE_SAMESITE = "Lax"

# Reviewers click around fast; the production 20/hour anon limit would lock the
# login screen during a demo. The login scope (5/min) stays on.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {"login": "5/min", "user": "10000/hour", "anon": "200/hour"},
}

# Keep the console notification backend loud in dev.
LOGGING["root"]["level"] = "INFO"  # noqa: F405
