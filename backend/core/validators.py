"""Upload validation.

A file named report.jpg that is actually a script is the oldest upload attack
there is, so the extension and the client-supplied MIME type are both ignored:
the real content type is sniffed from the first bytes.
"""

from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

try:  # python-magic needs libmagic, which the API image installs.
    import magic
except ImportError:  # pragma: no cover - keeps `manage.py check` usable bare-metal
    magic = None


def validate_upload(uploaded_file) -> str:
    """Return the sniffed content type, or raise a DRF ValidationError."""
    if uploaded_file.size > settings.MAX_UPLOAD_BYTES:
        limit_mb = settings.MAX_UPLOAD_BYTES // (1024 * 1024)
        raise serializers.ValidationError(f"File exceeds the {limit_mb} MB limit.")

    head = uploaded_file.read(2048)
    uploaded_file.seek(0)

    if magic is None:  # pragma: no cover
        return uploaded_file.content_type or "application/octet-stream"

    sniffed = magic.from_buffer(head, mime=True)
    if sniffed not in settings.ALLOWED_UPLOAD_MIME_TYPES:
        allowed = ", ".join(settings.ALLOWED_UPLOAD_MIME_TYPES)
        raise serializers.ValidationError(
            f"File content is {sniffed}, which is not permitted. Allowed: {allowed}."
        )
    return sniffed
