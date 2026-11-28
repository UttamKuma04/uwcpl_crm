from rest_framework import serializers

from catalog.models import LostReason, PlantType, PriceMaster, SourceChannel


class LookupSerializer(serializers.Serializer):
    """Shared shape for every dropdown row."""

    id = serializers.IntegerField(read_only=True)
    code = serializers.CharField(read_only=True)
    label = serializers.CharField(read_only=True)


class SourceChannelSerializer(serializers.ModelSerializer):
    class Meta:
        model = SourceChannel
        fields = ["id", "code", "label", "sort_order"]


class PlantTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlantType
        fields = ["id", "code", "label"]


class LostReasonSerializer(serializers.ModelSerializer):
    class Meta:
        model = LostReason
        fields = ["id", "code", "label"]


class PriceMasterSerializer(serializers.ModelSerializer):
    """Read-only everywhere in the API. Writes go through the Django admin."""

    class Meta:
        model = PriceMaster
        fields = [
            "id",
            "item_code",
            "description",
            "uom",
            "unit_price",
            "gst_rate",
            "category",
            "is_active",
            "effective_from",
        ]
        read_only_fields = fields
