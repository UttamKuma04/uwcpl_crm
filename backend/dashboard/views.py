"""Dashboard endpoint.

Every role gets the same code path; only the scoped queryset differs, so Sales
sees its own conversion rate and Admin sees the company's.
"""

from __future__ import annotations

from datetime import date, timedelta

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.mixins import scope_enquiries
from core.permissions import HasAction
from dashboard.services import cached_summary
from enquiries.models import Enquiry

DEFAULT_WINDOW_DAYS = 90


class DashboardSummaryView(APIView):
    permission_classes = [IsAuthenticated, HasAction]
    required_action = "dashboard.view"

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", required=False, type=str, description="YYYY-MM-DD"),
            OpenApiParameter("date_to", required=False, type=str, description="YYYY-MM-DD"),
        ],
        responses={200: dict},
    )
    def get(self, request):
        today = date.today()
        try:
            date_to = (
                date.fromisoformat(request.query_params["date_to"])
                if request.query_params.get("date_to")
                else today
            )
            date_from = (
                date.fromisoformat(request.query_params["date_from"])
                if request.query_params.get("date_from")
                else date_to - timedelta(days=DEFAULT_WINDOW_DAYS)
            )
        except ValueError:
            return Response(
                {
                    "detail": "Dates must be ISO format (YYYY-MM-DD).",
                    "code": "invalid_date",
                    "fields": {},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if date_from > date_to:
            return Response(
                {
                    "detail": "date_from cannot be after date_to.",
                    "code": "invalid_range",
                    "fields": {"date_from": ["Must be on or before date_to."]},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        scope_qs = scope_enquiries(Enquiry.objects.all(), request.user)
        payload = cached_summary(
            user=request.user, scope_qs=scope_qs, date_from=date_from, date_to=date_to
        )
        return Response({**payload, "scope": request.user.role})
