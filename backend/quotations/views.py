"""Quotation endpoints."""

from __future__ import annotations

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.mixins import ScopedQuerysetMixin, scope_enquiries
from core.permissions import HasAction
from enquiries.models import Enquiry
from quotations import services
from quotations.models import Quotation
from quotations.serializers import (
    QuotationCreateSerializer,
    QuotationDetailSerializer,
)


class QuotationViewSet(
    ScopedQuerysetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Read access to quotations, scoped through their enquiry.

    `scope_prefix` is how the enquiry scoping rules reach a model one hop away:
    a Sales user sees quotations on enquiries they own, and nothing else.
    """

    serializer_class = QuotationDetailSerializer
    permission_classes = [IsAuthenticated, HasAction]
    required_action_map = {
        "list": "quotation.view",
        "retrieve": "quotation.view",
        "send": "quotation.create",
        "pdf": "quotation.view",
    }
    scope_prefix = "enquiry__"
    filterset_fields = ["enquiry", "status", "version"]
    queryset = Quotation.objects.all()

    def get_queryset(self):
        qs = self.queryset.select_related(
            "enquiry", "enquiry__customer", "created_by"
        ).prefetch_related("items")
        return self.scope_queryset(qs, self.request.user)

    @extend_schema(request=None, responses={200: QuotationDetailSerializer})
    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        """Mark SENT. After this the quotation is immutable; only a new version
        can supersede it."""
        quotation = self.get_object()
        services.send_quotation(quotation=quotation, actor=request.user)
        return Response(QuotationDetailSerializer(self.get_queryset().get(pk=pk)).data)

    @extend_schema(responses={200: dict, 202: dict})
    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        """Return a link to the rendered PDF, generating it if needed.

        Rendering happens in a Celery task: WeasyPrint takes a couple of
        seconds, which would turn a 150 ms endpoint into a 3-second one and tie
        up a worker that could serve twenty other requests.
        """
        from django.core.files.storage import default_storage

        from quotations.tasks import render_quotation_pdf

        quotation = self.get_object()
        if quotation.pdf_key and default_storage.exists(quotation.pdf_key):
            # Absolute, because the web client is served from a different
            # origin than the API and a relative /media/... path would resolve
            # against the frontend. With S3 this is a presigned URL.
            url = request.build_absolute_uri(default_storage.url(quotation.pdf_key))
            return Response({"url": url, "status": "ready"})

        render_quotation_pdf.delay(quotation.pk)
        return Response(
            {"status": "generating", "detail": "Ask again in a moment."},
            status=status.HTTP_202_ACCEPTED,
        )


class EnquiryQuotationCreateView(APIView):
    """POST /api/v1/enquiries/{id}/quotations/ — create the next version."""

    permission_classes = [IsAuthenticated, HasAction]
    required_action = "quotation.create"

    @extend_schema(request=QuotationCreateSerializer, responses={201: QuotationDetailSerializer})
    def post(self, request, enquiry_id: int):
        # Scoped lookup: a Sales user cannot quote on someone else's enquiry,
        # and an out-of-scope id is a 404 rather than a 403.
        scoped = scope_enquiries(Enquiry.objects.all(), request.user)
        enquiry = get_object_or_404(scoped, pk=enquiry_id)

        payload = QuotationCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        quotation = services.create_revision(
            enquiry=enquiry,
            actor=request.user,
            items=[dict(row) for row in payload.validated_data["items"]],
            valid_until=payload.validated_data.get("valid_until"),
            terms=payload.validated_data.get("terms", ""),
        )
        fresh = (
            Quotation.objects.select_related("enquiry", "enquiry__customer", "created_by")
            .prefetch_related("items")
            .get(pk=quotation.pk)
        )
        return Response(QuotationDetailSerializer(fresh).data, status=status.HTTP_201_CREATED)
