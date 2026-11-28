from __future__ import annotations

from decimal import Decimal

from rest_framework import serializers

from accounts.serializers import UserSummarySerializer
from quotations.models import Quotation, QuotationItem


class QuotationItemSerializer(serializers.ModelSerializer):
    """Every value here is the snapshot, not a live Price Master lookup."""

    class Meta:
        model = QuotationItem
        fields = [
            "id",
            "price_master",
            "item_code",
            "description",
            "uom",
            "qty",
            "unit_price",
            "discount_pct",
            "gst_rate",
            "line_total",
        ]
        read_only_fields = fields


class QuotationSummarySerializer(serializers.ModelSerializer):
    """Embedded in the enquiry detail payload: totals only, no lines."""

    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Quotation
        fields = [
            "id",
            "version",
            "status",
            "status_label",
            "subtotal",
            "tax_total",
            "grand_total",
            "valid_until",
            "sent_at",
            "created_at",
        ]
        read_only_fields = fields


class QuotationDetailSerializer(serializers.ModelSerializer):
    items = QuotationItemSerializer(many=True, read_only=True)
    created_by = UserSummarySerializer(read_only=True)
    enquiry_code = serializers.CharField(source="enquiry.code", read_only=True)
    customer_name = serializers.CharField(source="enquiry.customer.name", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Quotation
        fields = [
            "id",
            "enquiry",
            "enquiry_code",
            "customer_name",
            "version",
            "status",
            "status_label",
            "subtotal",
            "tax_total",
            "grand_total",
            "valid_until",
            "terms",
            "sent_at",
            "pdf_key",
            "created_by",
            "created_at",
            "items",
        ]
        read_only_fields = fields


class QuotationLineInputSerializer(serializers.Serializer):
    """What the Sales user supplies: an item and a quantity.

    Note what is *not* accepted: unit_price, description, gst_rate. Those come
    from the Price Master, server-side, which is what "read-only for Sales"
    means in practice — a crafted request cannot quote its own price.
    """

    item_code = serializers.CharField(max_length=40)
    qty = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))
    discount_pct = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=Decimal("0"),
        max_value=Decimal("100"),
        required=False,
        default=Decimal("0"),
    )


class QuotationCreateSerializer(serializers.Serializer):
    items = QuotationLineInputSerializer(many=True, min_length=1, max_length=50)
    valid_until = serializers.DateField(required=False, allow_null=True)
    terms = serializers.CharField(required=False, allow_blank=True, default="")

    def validate_items(self, value):
        codes = [row["item_code"] for row in value]
        duplicates = {code for code in codes if codes.count(code) > 1}
        if duplicates:
            repeated = ", ".join(sorted(duplicates))
            raise serializers.ValidationError(
                f"Each item may appear once per quotation. Repeated: {repeated}"
            )
        return value
