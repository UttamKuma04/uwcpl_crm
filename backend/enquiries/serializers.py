"""Enquiry serializers.

Two shapes for reads. The list serializer touches only columns reachable
through `select_related`, so the list endpoint stays at a constant query count
however many rows it returns — enforced by tests/test_query_budget.py.

Writes are deliberately narrow: no serializer anywhere accepts `status`. The
only way to change a status is to POST to the endpoint named after the
transition, which validates and audits it.
"""

from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from accounts.models import Role, User
from accounts.serializers import UserSummarySerializer
from catalog.models import LostReason, PlantType, Segment, SourceChannel
from catalog.serializers import LostReasonSerializer, PlantTypeSerializer, SourceChannelSerializer
from enquiries.models import Customer, Enquiry, EnquiryEvent, EnquiryType


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = [
            "id",
            "name",
            "contact_person",
            "phone",
            "email",
            "city",
            "state",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class CustomerInlineSerializer(serializers.Serializer):
    """Customer details typed straight into the create-enquiry form.

    The brief's create screen asks for customer name, contact and location on
    the same form as the requirement, so the API accepts them inline and the
    service reuses an existing customer when name and phone already match.
    """

    name = serializers.CharField(max_length=160)
    contact_person = serializers.CharField(max_length=120, required=False, allow_blank=True)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    city = serializers.CharField(max_length=80, required=False, allow_blank=True)
    state = serializers.CharField(max_length=80, required=False, allow_blank=True)


class EnquiryEventSerializer(serializers.ModelSerializer):
    actor = UserSummarySerializer(read_only=True)

    class Meta:
        model = EnquiryEvent
        fields = ["id", "from_status", "to_status", "actor", "comment", "created_at"]
        read_only_fields = fields


class EnquiryListSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_city = serializers.CharField(source="customer.city", read_only=True)
    source_label = serializers.CharField(source="source.label", read_only=True)
    plant_type_code = serializers.CharField(source="plant_type.code", read_only=True, default=None)
    owner_name = serializers.CharField(source="owner.full_name", read_only=True, default=None)
    assigned_tl_name = serializers.CharField(
        source="assigned_tl.full_name", read_only=True, default=None
    )
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Enquiry
        fields = [
            "id",
            "code",
            "customer_name",
            "customer_city",
            "source_label",
            "enquiry_type",
            "segment",
            "plant_type_code",
            "status",
            "status_label",
            "is_critical",
            "escalated_at",
            "owner_name",
            "assigned_tl_name",
            "next_follow_up_date",
            "po_amount",
            "order_date",
            "created_at",
        ]
        read_only_fields = fields


class EnquiryDetailSerializer(serializers.ModelSerializer):
    customer = CustomerSerializer(read_only=True)
    source = SourceChannelSerializer(read_only=True)
    plant_type = PlantTypeSerializer(read_only=True)
    lost_reason = LostReasonSerializer(read_only=True)
    owner = UserSummarySerializer(read_only=True)
    assigned_tl = UserSummarySerializer(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    events = EnquiryEventSerializer(many=True, read_only=True)
    tasks = serializers.SerializerMethodField()
    quotations = serializers.SerializerMethodField()
    followups = serializers.SerializerMethodField()

    class Meta:
        model = Enquiry
        fields = [
            "id",
            "code",
            "customer",
            "source",
            "requirement",
            "enquiry_type",
            "segment",
            "plant_type",
            "status",
            "status_label",
            "is_critical",
            "escalated_at",
            "owner",
            "assigned_tl",
            "next_follow_up_date",
            "po_amount",
            "order_date",
            "lost_reason",
            "closed_at",
            "created_at",
            "updated_at",
            "events",
            "tasks",
            "quotations",
            "followups",
        ]
        read_only_fields = fields

    def get_tasks(self, obj) -> list[dict]:
        from fieldwork.serializers import SiteTaskSummarySerializer

        return SiteTaskSummarySerializer(obj.tasks.all(), many=True).data

    def get_quotations(self, obj) -> list[dict]:
        from quotations.serializers import QuotationSummarySerializer

        return QuotationSummarySerializer(obj.quotations.all(), many=True).data

    def get_followups(self, obj) -> list[dict]:
        from followups.serializers import FollowUpSerializer

        return FollowUpSerializer(obj.followups.all(), many=True).data


class EnquiryCreateSerializer(serializers.Serializer):
    """The create-enquiry form.

    Note what is absent: no code, no status, no owner. The code is generated by
    the service (concurrency-safe), the status is always NEW, and the owner is
    the Sales user creating it.
    """

    customer = CustomerInlineSerializer(required=False)
    customer_id = serializers.PrimaryKeyRelatedField(
        queryset=Customer.objects.all(), required=False, allow_null=True
    )
    source_id = serializers.PrimaryKeyRelatedField(
        queryset=SourceChannel.objects.filter(is_active=True)
    )
    requirement = serializers.CharField()
    is_critical = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if not attrs.get("customer") and not attrs.get("customer_id"):
            raise serializers.ValidationError(
                {"customer": ["Provide either customer details or an existing customer_id."]}
            )
        return attrs


class ClassifySerializer(serializers.Serializer):
    enquiry_type = serializers.ChoiceField(choices=EnquiryType.choices)
    segment = serializers.ChoiceField(choices=Segment.choices, required=False, allow_null=True)
    plant_type_id = serializers.PrimaryKeyRelatedField(
        queryset=PlantType.objects.filter(is_active=True), required=False, allow_null=True
    )


class AssignTLSerializer(serializers.Serializer):
    """Omit team_leader_id to let the routing table decide."""

    team_leader_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=Role.TEAM_LEADER, is_active=True),
        required=False,
        allow_null=True,
    )


class WinSerializer(serializers.Serializer):
    po_amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0.01"))
    order_date = serializers.DateField()


class LoseSerializer(serializers.Serializer):
    lost_reason_id = serializers.PrimaryKeyRelatedField(
        queryset=LostReason.objects.filter(is_active=True)
    )
    comment = serializers.CharField(required=False, allow_blank=True, default="")
