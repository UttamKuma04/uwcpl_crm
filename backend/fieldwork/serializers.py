from __future__ import annotations

import uuid
from decimal import Decimal

from rest_framework import serializers

from accounts.models import Role, User
from accounts.serializers import UserSummarySerializer
from catalog.models import PlantType
from catalog.serializers import PlantTypeSerializer
from enquiries.models import Enquiry
from fieldwork.models import MeasurementUnit, SitePhoto, SiteReport, SiteTask, TaskEvent


class TaskEventSerializer(serializers.ModelSerializer):
    actor = UserSummarySerializer(read_only=True)

    class Meta:
        model = TaskEvent
        fields = ["id", "from_status", "to_status", "actor", "comment", "created_at"]
        read_only_fields = fields


class SiteTaskSummarySerializer(serializers.ModelSerializer):
    """Embedded in the enquiry detail payload."""

    assigned_to_name = serializers.CharField(source="assigned_to.full_name", read_only=True)
    assigned_by_name = serializers.CharField(source="assigned_by.full_name", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = SiteTask
        fields = [
            "id",
            "status",
            "status_label",
            "assigned_to_name",
            "assigned_by_name",
            "due_date",
            "started_at",
            "submitted_at",
            "created_at",
        ]
        read_only_fields = fields


class SiteTaskListSerializer(serializers.ModelSerializer):
    enquiry_code = serializers.CharField(source="enquiry.code", read_only=True)
    customer_name = serializers.CharField(source="enquiry.customer.name", read_only=True)
    customer_city = serializers.CharField(source="enquiry.customer.city", read_only=True)
    requirement = serializers.CharField(source="enquiry.requirement", read_only=True)
    plant_type_code = serializers.CharField(
        source="enquiry.plant_type.code", read_only=True, default=None
    )
    assigned_to = UserSummarySerializer(read_only=True)
    assigned_by = UserSummarySerializer(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    latest_report_id = serializers.SerializerMethodField()

    class Meta:
        model = SiteTask
        fields = [
            "id",
            "enquiry",
            "enquiry_code",
            "customer_name",
            "customer_city",
            "requirement",
            "plant_type_code",
            "assigned_to",
            "assigned_by",
            "status",
            "status_label",
            "due_date",
            "instructions",
            "started_at",
            "submitted_at",
            "created_at",
            "latest_report_id",
        ]
        read_only_fields = fields

    def get_latest_report_id(self, obj) -> int | None:
        reports = list(obj.reports.all())
        if not reports:
            return None
        return max(reports, key=lambda r: r.attempt).pk


class SiteTaskCreateSerializer(serializers.Serializer):
    """A team leader assigning a site visit."""

    enquiry_id = serializers.PrimaryKeyRelatedField(queryset=Enquiry.objects.all())
    assigned_to_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(role=Role.TECHNICIAN, is_active=True)
    )
    due_date = serializers.DateField(required=False, allow_null=True)
    instructions = serializers.CharField(required=False, allow_blank=True, default="")


class SitePhotoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = SitePhoto
        fields = [
            "id",
            "client_uuid",
            "storage_key",
            "url",
            "taken_at",
            "gps_lat",
            "gps_lng",
            "checksum",
            "sort_order",
        ]
        read_only_fields = fields

    def get_url(self, obj) -> str:
        """A time-limited URL, never a public one.

        With S3 configured this is a presigned link. Locally it is the media
        URL, made absolute against the API host: the web client runs on a
        different port, so a relative /media/... path would resolve against the
        frontend origin and 404.
        """
        from django.core.files.storage import default_storage

        try:
            url = default_storage.url(obj.storage_key)
        except Exception:
            return ""
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url


class SiteReportSerializer(serializers.ModelSerializer):
    plant_type = PlantTypeSerializer(read_only=True)
    photos = SitePhotoSerializer(many=True, read_only=True)
    reviewed_by = UserSummarySerializer(read_only=True)
    task_status = serializers.CharField(source="task.status", read_only=True)
    enquiry_code = serializers.CharField(source="task.enquiry.code", read_only=True)
    customer_name = serializers.CharField(source="task.enquiry.customer.name", read_only=True)
    technician_name = serializers.CharField(source="task.assigned_to.full_name", read_only=True)

    class Meta:
        model = SiteReport
        fields = [
            "id",
            "task",
            "task_status",
            "enquiry_code",
            "customer_name",
            "technician_name",
            "client_uuid",
            "attempt",
            "plant_type",
            "height",
            "width",
            "unit",
            "erection_location",
            "layout_notes",
            "water_sample_id",
            "captured_at",
            "gps_lat",
            "gps_lng",
            "submitted_at",
            # Part 2 reads this to show the technician what to correct.
            "review_comment",
            "reviewed_by",
            "reviewed_at",
            "photos",
            "created_at",
        ]
        read_only_fields = fields


class SiteReportCreateSerializer(serializers.Serializer):
    """The Part 2 contract, built now and used by the web technician screen too.

    `client_uuid` is generated on the device. Combined with the unique
    constraint on the column, a retried sync is a no-op instead of a duplicate.
    """

    task_id = serializers.PrimaryKeyRelatedField(queryset=SiteTask.objects.all())
    client_uuid = serializers.UUIDField(default=uuid.uuid4)
    plant_type_id = serializers.PrimaryKeyRelatedField(
        queryset=PlantType.objects.filter(is_active=True), required=False, allow_null=True
    )
    # Serializer validation is the real gate; the CHECK constraint behind it is
    # the last line of defence, and zod on the form is only for UX.
    height = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01"), max_value=Decimal("100000")
    )
    width = serializers.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal("0.01"), max_value=Decimal("100000")
    )
    unit = serializers.ChoiceField(choices=MeasurementUnit.choices, default=MeasurementUnit.M)
    erection_location = serializers.CharField(max_length=200, required=False, allow_blank=True)
    layout_notes = serializers.CharField(required=False, allow_blank=True)
    water_sample_id = serializers.CharField(max_length=60, required=False, allow_blank=True)
    captured_at = serializers.DateTimeField(required=False, allow_null=True)
    gps_lat = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    gps_lng = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )


class ReviewSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class PresignSerializer(serializers.Serializer):
    """POST /site-photos/presign/ — Part 2 uploads straight to S3.

    A 4 MB photo streamed through Django would tie up a worker that could serve
    twenty other requests, so the bytes never touch the API.
    """

    report_id = serializers.PrimaryKeyRelatedField(queryset=SiteReport.objects.all())
    files = serializers.ListField(
        child=serializers.CharField(max_length=120), min_length=1, max_length=20
    )
    content_type = serializers.ChoiceField(
        choices=["image/jpeg", "image/png", "image/webp"], default="image/jpeg"
    )


class SitePhotoRegisterSerializer(serializers.Serializer):
    """Confirm an upload that went straight to storage."""

    report_id = serializers.PrimaryKeyRelatedField(queryset=SiteReport.objects.all())
    client_uuid = serializers.UUIDField()
    storage_key = serializers.CharField(max_length=300)
    taken_at = serializers.DateTimeField(required=False, allow_null=True)
    gps_lat = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    gps_lng = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    checksum = serializers.CharField(max_length=64, required=False, allow_blank=True)
    sort_order = serializers.IntegerField(required=False, default=0)
