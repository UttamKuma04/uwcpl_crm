"""Reference-data endpoints.

/lookups/ answers the whole Create Enquiry form in one request. Four separate
list endpoints would mean four round trips on mount for data that changes a few
times a year, so it is assembled once and cached for an hour.
"""

from django.conf import settings
from django.core.cache import cache
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import LostReason, PlantType, PriceMaster, Segment, SourceChannel
from catalog.serializers import (
    LostReasonSerializer,
    PlantTypeSerializer,
    PriceMasterSerializer,
    SourceChannelSerializer,
)
from core.permissions import HasAction

LOOKUPS_CACHE_KEY = "lookups:v1"


def _build_lookups() -> dict:
    from enquiries.models import EnquiryType

    return {
        "source_channels": SourceChannelSerializer(
            SourceChannel.objects.filter(is_active=True), many=True
        ).data,
        "plant_types": PlantTypeSerializer(
            PlantType.objects.filter(is_active=True), many=True
        ).data,
        "lost_reasons": LostReasonSerializer(
            LostReason.objects.filter(is_active=True), many=True
        ).data,
        "segments": [{"code": c, "label": lbl} for c, lbl in Segment.choices],
        "enquiry_types": [{"code": c, "label": lbl} for c, lbl in EnquiryType.choices],
    }


def invalidate_lookups_cache() -> None:
    cache.delete(LOOKUPS_CACHE_KEY)


class LookupsView(APIView):
    """GET /api/v1/lookups/ — every dropdown the UI needs, in one response."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: dict})
    def get(self, _request):
        payload = cache.get(LOOKUPS_CACHE_KEY)
        if payload is None:
            payload = _build_lookups()
            cache.set(LOOKUPS_CACHE_KEY, payload, settings.LOOKUPS_CACHE_SECONDS)
        return Response(payload)


class PriceMasterViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """GET /api/v1/price-master/ — read-only for every role.

    There is deliberately no create/update/destroy here. "Editable by Admin
    only" is enforced by the absence of a write path, not by a permission check
    on one that exists; writes happen in the Django admin, which records
    price_history through a signal.
    """

    serializer_class = PriceMasterSerializer
    permission_classes = [IsAuthenticated, HasAction]
    required_action = "price.read"
    pagination_class = None  # eight items; a cursor would be noise
    filterset_fields = ["category", "is_active"]
    queryset = PriceMaster.objects.filter(is_active=True).order_by("item_code")
