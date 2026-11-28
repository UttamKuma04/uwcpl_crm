"""Enquiry endpoints.

State changes are POSTs to named sub-resources — /classify/, /assign-tl/,
/win/, /lose/ — rather than a PATCH on a status field. Each one validates its
own payload, is authorised by its own action, and writes its own audit row. A
generic `PATCH {status: ...}` would let any client drive an enquiry into any
state, and there would be nowhere natural to require a PO amount.

The views themselves only validate and authorise. Every decision is in
enquiries/services.py.
"""

from __future__ import annotations

from django.db.models import Prefetch
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.mixins import ScopedQuerysetMixin
from core.permissions import HasAction
from enquiries import services
from enquiries.filters import EnquiryFilter
from enquiries.models import Customer, Enquiry, EnquiryEvent
from enquiries.serializers import (
    AssignTLSerializer,
    ClassifySerializer,
    CustomerSerializer,
    EnquiryCreateSerializer,
    EnquiryDetailSerializer,
    EnquiryEventSerializer,
    EnquiryListSerializer,
    LoseSerializer,
    WinSerializer,
)

LIST_RELATIONS = ("customer", "source", "owner", "assigned_tl", "plant_type")


class CustomerViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated, HasAction]
    required_action_map = {"list": "customer.view", "create": "customer.create"}
    queryset = Customer.objects.all()
    filterset_fields = ["city", "state"]

    def perform_create(self, serializer) -> None:
        serializer.save(created_by=self.request.user)


class EnquiryViewSet(
    ScopedQuerysetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAuthenticated, HasAction]
    required_action_map = {
        "list": "enquiry.view",
        "retrieve": "enquiry.view",
        "events": "enquiry.view",
        "routing": "enquiry.view",
        "create": "enquiry.create",
        "classify": "enquiry.classify",
        "assign_tl": "enquiry.assign_tl",
        "win": "enquiry.close",
        "lose": "enquiry.close",
    }
    filterset_class = EnquiryFilter
    queryset = Enquiry.objects.all()

    def get_queryset(self):
        """Scope first, then optimise.

        The scoping call is what makes an out-of-scope id a 404: the row is
        never in the queryset `get_object` looks in.
        """
        qs = self.queryset

        if self.action == "retrieve":
            from fieldwork.models import SiteTask
            from followups.models import FollowUp
            from quotations.models import Quotation

            qs = qs.select_related(*LIST_RELATIONS, "lost_reason").prefetch_related(
                Prefetch("events", queryset=EnquiryEvent.objects.select_related("actor")),
                Prefetch(
                    "tasks",
                    queryset=SiteTask.objects.select_related("assigned_to", "assigned_by"),
                ),
                Prefetch("quotations", queryset=Quotation.objects.all()),
                Prefetch("followups", queryset=FollowUp.objects.select_related("created_by")),
            )
        else:
            qs = qs.select_related(*LIST_RELATIONS)

        return self.scope_queryset(qs, self.request.user)

    def get_serializer_class(self):
        if self.action == "retrieve":
            return EnquiryDetailSerializer
        if self.action == "create":
            return EnquiryCreateSerializer
        return EnquiryListSerializer

    # ---------------------------------------------------------------- create
    @extend_schema(request=EnquiryCreateSerializer, responses={201: EnquiryDetailSerializer})
    def create(self, request):
        payload = EnquiryCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data

        customer = data.get("customer_id") or services.get_or_create_customer(
            actor=request.user, data=data["customer"]
        )
        enquiry = services.create_enquiry(
            actor=request.user,
            customer=customer,
            source=data["source_id"],
            requirement=data["requirement"],
            is_critical=data.get("is_critical", False),
        )
        return Response(self._detail(enquiry), status=status.HTTP_201_CREATED)

    # ------------------------------------------------------------ transitions
    @extend_schema(request=ClassifySerializer, responses={200: EnquiryDetailSerializer})
    @action(detail=True, methods=["post"])
    def classify(self, request, pk=None):
        enquiry = self.get_object()
        payload = ClassifySerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.classify_enquiry(
            enquiry=enquiry,
            actor=request.user,
            enquiry_type=payload.validated_data["enquiry_type"],
            segment=payload.validated_data.get("segment"),
            plant_type=payload.validated_data.get("plant_type_id"),
        )
        return Response(self._detail(enquiry))

    @extend_schema(request=AssignTLSerializer, responses={200: EnquiryDetailSerializer})
    @action(detail=True, methods=["post"], url_path="assign-tl")
    def assign_tl(self, request, pk=None):
        enquiry = self.get_object()
        payload = AssignTLSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.assign_team_leader(
            enquiry=enquiry,
            actor=request.user,
            team_leader=payload.validated_data.get("team_leader_id"),
        )
        return Response(self._detail(enquiry))

    @extend_schema(request=WinSerializer, responses={200: EnquiryDetailSerializer})
    @action(detail=True, methods=["post"])
    def win(self, request, pk=None):
        enquiry = self.get_object()
        payload = WinSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.mark_won(
            enquiry=enquiry,
            actor=request.user,
            po_amount=payload.validated_data["po_amount"],
            order_date=payload.validated_data["order_date"],
        )
        return Response(self._detail(enquiry))

    @extend_schema(request=LoseSerializer, responses={200: EnquiryDetailSerializer})
    @action(detail=True, methods=["post"])
    def lose(self, request, pk=None):
        enquiry = self.get_object()
        payload = LoseSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.mark_lost(
            enquiry=enquiry,
            actor=request.user,
            lost_reason=payload.validated_data["lost_reason_id"],
            comment=payload.validated_data.get("comment", ""),
        )
        return Response(self._detail(enquiry))

    # ------------------------------------------------------------------ reads
    @extend_schema(responses={200: EnquiryEventSerializer(many=True)})
    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        enquiry = self.get_object()
        events = enquiry.events.select_related("actor").all()
        return Response(EnquiryEventSerializer(events, many=True).data)

    @extend_schema(responses={200: dict})
    @action(detail=True, methods=["get"])
    def routing(self, request, pk=None):
        """What the routing table says, without changing anything.

        This is the endpoint behind the walkthrough's best demo: edit one rule
        row in the admin and this response changes immediately.
        """
        return Response(services.routing_suggestion(enquiry=self.get_object()))

    # ------------------------------------------------------------------ helper
    def _detail(self, enquiry: Enquiry) -> dict:
        """Re-read through the detail queryset so the response is fully hydrated."""
        self.action = "retrieve"
        fresh = self.get_queryset().get(pk=enquiry.pk)
        return EnquiryDetailSerializer(fresh).data
