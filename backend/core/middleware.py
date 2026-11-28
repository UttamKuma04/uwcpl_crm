"""Idempotent writes.

A client that sends `Idempotency-Key: <uuid>` on a write gets the *same*
response if the request arrives twice. Part 2's offline sync will retry over a
flaky network, and the fix has to be server-side: a mobile client cannot know
whether its first POST reached us before the connection dropped.

Why the cache and not a table: the record is short-lived (24 h) and
write-heavy, which is what Redis is for, and it keeps the schema at the 17
business tables rather than growing an 18th that nothing reports on.

Keying: method + path + the key header + a hash of the Authorization header.
The hash scopes the key to one caller without this middleware having to resolve
JWT auth (which happens later, inside DRF) and without ever storing the token.
"""

from __future__ import annotations

import hashlib
import json

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
HEADER = "HTTP_IDEMPOTENCY_KEY"


class IdempotencyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    @staticmethod
    def _cache_key(request) -> str:
        raw_key = request.META.get(HEADER, "")
        caller = hashlib.sha256(
            request.META.get("HTTP_AUTHORIZATION", "anonymous").encode()
        ).hexdigest()[:16]
        fingerprint = hashlib.sha256(
            f"{request.method}:{request.path}:{raw_key}:{caller}".encode()
        ).hexdigest()
        return f"idempotency:{fingerprint}"

    def __call__(self, request):
        key_header = request.META.get(HEADER)
        is_candidate = (
            key_header and request.method in WRITE_METHODS and request.path.startswith("/api/")
        )
        if not is_candidate:
            return self.get_response(request)

        cache_key = self._cache_key(request)
        stored = cache.get(cache_key)
        if stored is not None:
            response = JsonResponse(stored["body"], status=stored["status"], safe=False)
            response["Idempotent-Replay"] = "true"
            return response

        response = self.get_response(request)

        # Only successful writes are replayable. Replaying a 400 would pin a
        # client to an error it has since corrected.
        replayable = (
            200 <= response.status_code < 300
            and not getattr(response, "streaming", False)
            and response.get("Content-Type", "").startswith("application/json")
        )
        if replayable:
            try:
                body = json.loads(response.content or b"null")
            except (ValueError, UnicodeDecodeError):
                return response
            cache.set(
                cache_key,
                {"status": response.status_code, "body": body},
                timeout=settings.IDEMPOTENCY_CACHE_SECONDS,
            )
        return response
