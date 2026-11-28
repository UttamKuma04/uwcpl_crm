from rest_framework import serializers

from accounts.serializers import UserSummarySerializer
from followups.models import FollowUp


class FollowUpSerializer(serializers.ModelSerializer):
    created_by = UserSummarySerializer(read_only=True)

    class Meta:
        model = FollowUp
        fields = ["id", "remark", "next_follow_up_date", "created_by", "created_at"]
        read_only_fields = fields


class FollowUpCreateSerializer(serializers.Serializer):
    """One payload, because saving a remark and setting the next date is one
    requirement — and therefore one transaction."""

    remark = serializers.CharField()
    next_follow_up_date = serializers.DateField()


class DueFollowUpSerializer(serializers.Serializer):
    """The follow-up screen's row: enquiry identity plus the ageing bucket that
    Postgres computed."""

    id = serializers.IntegerField(read_only=True)
    code = serializers.CharField(read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_city = serializers.CharField(source="customer.city", read_only=True)
    phone = serializers.CharField(source="customer.phone", read_only=True)
    source_label = serializers.CharField(source="source.label", read_only=True)
    owner_name = serializers.CharField(source="owner.full_name", read_only=True, default=None)
    status = serializers.CharField(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    requirement = serializers.CharField(read_only=True)
    next_follow_up_date = serializers.DateField(read_only=True)
    age_days = serializers.IntegerField(read_only=True)
    ageing_bucket = serializers.CharField(read_only=True)
