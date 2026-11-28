"""Follow-up endpoints.

The due list is one query for the whole screen: the ageing bucket is computed
by Postgres (see followups/services.ageing_annotation), the rows are scoped by
role, and a partial index covers the date filter.
"""

from __future__ import annotations

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.mixins import scope_enquiries
from core.permissions import HasAction
from enquiries.models import Enquiry
from followups import services
from followups.serializers import (
    DueFollowUpSerializer,
    FollowUpCreateSerializer,
    FollowUpSerializer,
)


class EnquiryFollowUpView(APIView):
    """GET/POST /api/v1/enquiries/{id}/followups/"""

    permission_classes = [IsAuthenticated, HasAction]
    required_action_map = {"get": "followup.view", "post": "followup.log"}

    def _enquiry(self, request, enquiry_id: int) -> Enquiry:
        scoped = scope_enquiries(Enquiry.objects.all(), request.user)
        return get_object_or_404(scoped, pk=enquiry_id)

    @extend_schema(responses={200: FollowUpSerializer(many=True)})
    def get(self, request, enquiry_id: int):
        enquiry = self._enquiry(request, enquiry_id)
        followups = enquiry.followups.select_related("created_by").all()
        return Response(FollowUpSerializer(followups, many=True).data)

    @extend_schema(request=FollowUpCreateSerializer, responses={201: FollowUpSerializer})
    def post(self, request, enquiry_id: int):
        enquiry = self._enquiry(request, enquiry_id)
        payload = FollowUpCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        followup = services.log_followup(
            enquiry=enquiry,
            actor=request.user,
            remark=payload.validated_data["remark"],
            next_date=payload.validated_data["next_follow_up_date"],
        )
        return Response(FollowUpSerializer(followup).data, status=status.HTTP_201_CREATED)


class DueFollowUpsView(APIView):
    """GET /api/v1/followups/due/ — today's pending items with ageing buckets."""

    permission_classes = [IsAuthenticated, HasAction]
    required_action = "followup.view"

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "on_date",
                description="Defaults to today. Anything due on or before it is pending.",
                required=False,
                type=str,
            ),
            OpenApiParameter(
                "bucket",
                description="Filter to one ageing bucket: 0-30, 31-90 or 90+.",
                required=False,
                type=str,
            ),
        ],
        responses={200: dict},
    )
    def get(self, request):
        from datetime import date

        on_date = None
        if request.query_params.get("on_date"):
            try:
                on_date = date.fromisoformat(request.query_params["on_date"])
            except ValueError:
                return Response(
                    {
                        "detail": "on_date must be ISO format (YYYY-MM-DD).",
                        "code": "invalid_date",
                        "fields": {"on_date": ["Expected YYYY-MM-DD."]},
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        scope_qs = scope_enquiries(Enquiry.objects.all(), request.user)
        rows = services.due_followups(scope_qs=scope_qs, on_date=on_date)

        bucket = request.query_params.get("bucket")
        counts = services.bucket_counts(scope_qs=scope_qs, on_date=on_date)
        if bucket in services.AGEING_BUCKETS:
            rows = rows.filter(ageing_bucket=bucket)

        return Response(
            {
                "ageing_definition": "Days since the enquiry was created.",
                "buckets": counts,
                "total": sum(counts.values()),
                "results": DueFollowUpSerializer(rows, many=True).data,
            }
        )
