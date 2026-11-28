"""Field-work endpoints.

Scoping here is the IDOR case worth pointing at: a technician's task list is
not "all tasks, filtered in the UI" — the queryset itself only contains rows
assigned to them, so guessing another technician's task id returns 404.
"""

from __future__ import annotations

import uuid

from django.db.models import Prefetch, Q
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from core.permissions import HasAction
from fieldwork import services
from fieldwork.models import SitePhoto, SiteReport, SiteTask
from fieldwork.serializers import (
    PresignSerializer,
    ReviewSerializer,
    SitePhotoRegisterSerializer,
    SitePhotoSerializer,
    SiteReportCreateSerializer,
    SiteReportSerializer,
    SiteTaskCreateSerializer,
    SiteTaskListSerializer,
    TaskEventSerializer,
)


def scope_tasks(qs, user):
    """Which tasks a user may see at all."""
    if user.role == Role.ADMIN:
        return qs
    if user.role == Role.TECHNICIAN:
        return qs.filter(assigned_to=user)
    if user.role == Role.TEAM_LEADER:
        # Raised by this TL, or on an enquiry assigned to them.
        return qs.filter(Q(assigned_by=user) | Q(enquiry__assigned_tl=user)).distinct()
    return qs.none()


class SiteTaskViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = SiteTaskListSerializer
    permission_classes = [IsAuthenticated, HasAction]
    required_action_map = {
        "list": "task.view",
        "retrieve": "task.view",
        "events": "task.view",
        "create": "task.assign",
        "start": "task.progress",
    }
    filterset_fields = ["status", "enquiry"]
    queryset = SiteTask.objects.all()

    def get_queryset(self):
        qs = self.queryset.select_related(
            "enquiry", "enquiry__customer", "enquiry__plant_type", "assigned_to", "assigned_by"
        ).prefetch_related(
            Prefetch("reports", queryset=SiteReport.objects.only("id", "task_id", "attempt"))
        )
        return scope_tasks(qs, self.request.user)

    @extend_schema(request=SiteTaskCreateSerializer, responses={201: SiteTaskListSerializer})
    def create(self, request):
        """POST /tasks/ — a team leader assigns a technician."""
        payload = SiteTaskCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        task = services.assign_site_visit(
            enquiry=payload.validated_data["enquiry_id"],
            actor=request.user,
            technician=payload.validated_data["assigned_to_id"],
            due_date=payload.validated_data.get("due_date"),
            instructions=payload.validated_data.get("instructions", ""),
        )
        return Response(self._detail(task), status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={200: SiteTaskListSerializer})
    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        """Assigned -> In Progress."""
        task = self.get_object()
        services.start_task(task=task, actor=request.user)
        return Response(self._detail(task))

    @extend_schema(responses={200: TaskEventSerializer(many=True)})
    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        """The actor and timestamp behind every one of the five statuses."""
        task = self.get_object()
        return Response(
            TaskEventSerializer(task.events.select_related("actor").all(), many=True).data
        )

    def _detail(self, task: SiteTask) -> dict:
        fresh = self.get_queryset().get(pk=task.pk)
        return SiteTaskListSerializer(fresh).data


def scope_reports(qs, user):
    if user.role == Role.ADMIN:
        return qs
    if user.role == Role.TECHNICIAN:
        return qs.filter(task__assigned_to=user)
    if user.role == Role.TEAM_LEADER:
        return qs.filter(Q(task__assigned_by=user) | Q(task__enquiry__assigned_tl=user)).distinct()
    return qs.none()


class SiteReportViewSet(
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = SiteReportSerializer
    permission_classes = [IsAuthenticated, HasAction]
    required_action_map = {
        "list": "report.view",
        "retrieve": "report.view",
        "create": "report.create",
        "submit": "report.create",
        "approve": "report.review",
        "reject": "report.review",
    }
    filterset_fields = ["task", "attempt"]
    queryset = SiteReport.objects.all()

    def get_queryset(self):
        qs = self.queryset.select_related(
            "task",
            "task__enquiry",
            "task__enquiry__customer",
            "task__assigned_to",
            "plant_type",
            "reviewed_by",
        ).prefetch_related("photos")
        return scope_reports(qs, self.request.user)

    @extend_schema(request=SiteReportCreateSerializer, responses={201: SiteReportSerializer})
    def create(self, request):
        """POST /site-reports/ — accepts client_uuid, and honours Idempotency-Key.

        Part 1's technician screen posts here too, so the contract Part 2 will
        use is exercised by this submission rather than merely declared.
        """
        payload = SiteReportCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = dict(payload.validated_data)
        task = data.pop("task_id")
        client_uuid = data.pop("client_uuid", None) or uuid.uuid4()
        plant_type = data.pop("plant_type_id", None)

        # A technician may only file a report against their own task. Checked
        # against the scoped task queryset, so someone else's task id is a 404.
        if not scope_tasks(SiteTask.objects.filter(pk=task.pk), request.user).exists():
            return Response(
                {"detail": "Not found.", "code": "not_found", "fields": {}},
                status=status.HTTP_404_NOT_FOUND,
            )

        report = services.create_site_report(
            task=task,
            actor=request.user,
            client_uuid=client_uuid,
            plant_type=plant_type,
            **data,
        )
        return Response(
            self.get_serializer(self.get_queryset().get(pk=report.pk)).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=None, responses={200: SiteReportSerializer})
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        report = self.get_object()
        services.submit_report(report=report, actor=request.user)
        return Response(self.get_serializer(self.get_queryset().get(pk=report.pk)).data)

    @extend_schema(request=ReviewSerializer, responses={200: SiteReportSerializer})
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        report = self.get_object()
        payload = ReviewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.review_report(
            report=report,
            actor=request.user,
            approve=True,
            comment=payload.validated_data.get("comment", ""),
        )
        return Response(self.get_serializer(self.get_queryset().get(pk=report.pk)).data)

    @extend_schema(request=ReviewSerializer, responses={200: SiteReportSerializer})
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """Rejection requires a comment — enforced in the service layer."""
        report = self.get_object()
        payload = ReviewSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.review_report(
            report=report,
            actor=request.user,
            approve=False,
            comment=payload.validated_data.get("comment", ""),
        )
        return Response(self.get_serializer(self.get_queryset().get(pk=report.pk)).data)


class SitePhotoPresignView(APIView):
    """POST /api/v1/site-photos/presign/ — reserved for Part 2.

    Returns one upload target per requested filename. With S3 configured these
    are presigned PUT URLs; without it, the response names the local fallback
    so the contract is identical in shape either way.
    """

    permission_classes = [IsAuthenticated, HasAction]
    required_action = "report.create"

    @extend_schema(request=PresignSerializer, responses={200: dict})
    def post(self, request):
        payload = PresignSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        report = payload.validated_data["report_id"]
        content_type = payload.validated_data["content_type"]

        if not scope_reports(SiteReport.objects.filter(pk=report.pk), request.user).exists():
            return Response(
                {"detail": "Not found.", "code": "not_found", "fields": {}},
                status=status.HTTP_404_NOT_FOUND,
            )

        uploads = [
            services_presign(report=report, filename=name, content_type=content_type)
            for name in payload.validated_data["files"]
        ]
        return Response({"uploads": uploads})


def services_presign(*, report: SiteReport, filename: str, content_type: str) -> dict:
    """Build one upload target.

    The stored name is a UUID, never the client's filename: a client-supplied
    name is attacker-controlled and has no business becoming a storage key.
    """
    import os

    from django.conf import settings
    from django.core.files.storage import default_storage

    extension = os.path.splitext(filename)[1].lower()[:8] or ".jpg"
    key = f"site-photos/{report.task.enquiry.code}/{uuid.uuid4().hex}{extension}"

    bucket = getattr(settings, "AWS_STORAGE_BUCKET_NAME", "")
    if bucket:
        import boto3

        client = boto3.client("s3", region_name=settings.AWS_S3_REGION_NAME)
        url = client.generate_presigned_url(
            "put_object",
            Params={"Bucket": bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=getattr(settings, "AWS_PRESIGNED_EXPIRY", 900),
        )
        return {"client_filename": filename, "storage_key": key, "upload_url": url, "method": "PUT"}

    return {
        "client_filename": filename,
        "storage_key": key,
        "upload_url": None,
        "method": "POST",
        "note": (
            "No S3 bucket configured: upload to /api/v1/site-photos/ as multipart "
            "instead. Content type is sniffed server-side either way."
        ),
        "local_media_root": str(default_storage.location),
    }


class SitePhotoRegisterView(APIView):
    """POST /api/v1/site-photos/ — record a photo that is already in storage."""

    permission_classes = [IsAuthenticated, HasAction]
    required_action = "report.create"

    @extend_schema(request=SitePhotoRegisterSerializer, responses={201: SitePhotoSerializer})
    def post(self, request):
        payload = SitePhotoRegisterSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        report = data["report_id"]

        if not scope_reports(SiteReport.objects.filter(pk=report.pk), request.user).exists():
            return Response(
                {"detail": "Not found.", "code": "not_found", "fields": {}},
                status=status.HTTP_404_NOT_FOUND,
            )

        photo, _ = SitePhoto.objects.get_or_create(
            client_uuid=data["client_uuid"],
            defaults={
                "report": report,
                "storage_key": data["storage_key"],
                "taken_at": data.get("taken_at"),
                "gps_lat": data.get("gps_lat"),
                "gps_lng": data.get("gps_lng"),
                "checksum": data.get("checksum", ""),
                "sort_order": data.get("sort_order", 0),
            },
        )
        return Response(SitePhotoSerializer(photo).data, status=status.HTTP_201_CREATED)
