"""One error shape for the whole API.

    {"detail": "...", "code": "...", "fields": {"height": ["Must be greater than 0."]}}

The React forms bind field errors generically off `fields`, so a new form needs
no new error-handling code.

Domain exceptions carry their own status and code. A service raises
`InvalidTransition`; it does not know or care that it becomes a 409.
"""

from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.utils import IntegrityError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class DomainError(Exception):
    """Base for business-rule failures raised by the service layer."""

    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "domain_error"
    default_detail = "The request could not be processed."

    def __init__(self, detail: str | None = None, *, fields: dict | None = None):
        self.detail = detail or self.default_detail
        self.fields = fields or {}
        super().__init__(self.detail)


class BusinessRuleViolation(DomainError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    code = "business_rule_violation"
    default_detail = "That operation is not allowed in the current state."


def _flatten(detail) -> dict:
    """Turn a DRF ValidationError detail into {field: [messages]}."""
    if isinstance(detail, dict):
        return {
            key: value if isinstance(value, list) else [str(value)] for key, value in detail.items()
        }
    if isinstance(detail, list):
        return {"non_field_errors": [str(item) for item in detail]}
    return {}


def api_exception_handler(exc, context):
    """DRF EXCEPTION_HANDLER. Normalises everything into one envelope."""
    # 1. Service-layer domain errors.
    if isinstance(exc, DomainError):
        return Response(
            {"detail": exc.detail, "code": exc.code, "fields": exc.fields},
            status=exc.status_code,
        )

    # 2. A model's full_clean / CheckConstraint message arriving as a Django error.
    if isinstance(exc, DjangoValidationError):
        fields = getattr(exc, "message_dict", None) or {}
        return Response(
            {
                "detail": "Validation failed.",
                "code": "validation_error",
                "fields": fields or {"non_field_errors": list(exc.messages)},
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # 3. A database CHECK constraint firing is a real bug *or* a bypassed
    #    serializer. Either way the client gets a clean 409, not a 500 page.
    if isinstance(exc, IntegrityError):
        return Response(
            {
                "detail": "The database rejected this change: " + str(exc).split("\n")[0],
                "code": "integrity_error",
                "fields": {},
            },
            status=status.HTTP_409_CONFLICT,
        )

    response = drf_exception_handler(exc, context)
    if response is None:
        return None  # unhandled -> Django's 500 path, logged and reported

    code = getattr(exc, "default_code", "error")
    if isinstance(exc, Http404):
        detail, fields = "Not found.", {}
    elif isinstance(exc, PermissionDenied):
        detail, fields = str(exc.detail), {}
    elif isinstance(exc, APIException) and isinstance(exc.detail, (dict, list)):
        detail, fields = "Validation failed.", _flatten(exc.detail)
    else:
        detail, fields = str(getattr(exc, "detail", exc)), {}

    response.data = {"detail": detail, "code": code, "fields": fields}
    return response
