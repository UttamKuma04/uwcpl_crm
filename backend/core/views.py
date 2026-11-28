"""Liveness and readiness.

/healthz says the process is up. /readyz says it can actually serve: a load
balancer needs the difference so it can route around a container whose database
connection has died instead of sending it traffic that will 500.
"""

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse


def healthz(_request) -> JsonResponse:
    return JsonResponse({"status": "ok"})


def readyz(_request) -> JsonResponse:
    checks: dict[str, str] = {}
    status = 200

    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {exc.__class__.__name__}"
        status = 503

    try:
        cache.set("readyz", "ping", 5)
        checks["cache"] = "ok" if cache.get("readyz") == "ping" else "error: no round trip"
    except Exception as exc:
        checks["cache"] = f"error: {exc.__class__.__name__}"
        status = 503

    return JsonResponse(
        {"status": "ok" if status == 200 else "degraded", "checks": checks}, status=status
    )
