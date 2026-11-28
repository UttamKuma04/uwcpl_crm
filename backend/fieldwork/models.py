"""Site visits, reports and photos.

This is the seam between Part 1 and Part 2: a team leader assigns a task here
and reviews the result here, while the technician's half of the flow happens on
the mobile app against the same rows.

Two columns exist purely for that second client. `client_uuid` is generated on
the device, so a sync that retries over a flaky network cannot create a
duplicate report. `attempt` increments on resubmission after a rejection, and
each attempt is a new row — the earlier values are kept, not overwritten,
because "what did the technician originally report?" is an audit question.
"""

from django.conf import settings
from django.db import models

from catalog.models import PlantType
from core.models import ActorStampedModel, TimeStampedModel
from enquiries.models import Enquiry


class TaskStatus(models.TextChoices):
    ASSIGNED = "ASSIGNED", "Assigned"
    IN_PROGRESS = "IN_PROGRESS", "In Progress"
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved"
    REJECTED = "REJECTED", "Rejected"


class MeasurementUnit(models.TextChoices):
    MM = "MM", "Millimetres"
    CM = "CM", "Centimetres"
    M = "M", "Metres"
    FT = "FT", "Feet"


class SiteTask(ActorStampedModel):
    """One site visit assignment."""

    enquiry = models.ForeignKey(Enquiry, on_delete=models.CASCADE, related_name="tasks")
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="site_tasks"
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="assigned_site_tasks"
    )
    status = models.CharField(
        max_length=20, choices=TaskStatus.choices, default=TaskStatus.ASSIGNED
    )
    due_date = models.DateField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    instructions = models.TextField(blank=True)

    class Meta:
        db_table = "site_task"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["assigned_to", "status"], name="task_assignee_status_idx"),
        ]

    def __str__(self) -> str:
        return f"Task #{self.pk} ({self.status}) for enquiry {self.enquiry_id}"

    @property
    def latest_report(self):
        return self.reports.order_by("-attempt").first()


class TaskEvent(TimeStampedModel):
    """Append-only. Same audit pattern as enquiry_event, and the reason the five
    task statuses each carry an actor and a timestamp."""

    task = models.ForeignKey(SiteTask, on_delete=models.CASCADE, related_name="events")
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    comment = models.TextField(blank=True)

    class Meta:
        db_table = "task_event"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["task", "-created_at"], name="task_event_time_idx")]

    def __str__(self) -> str:
        return f"{self.task_id}: {self.from_status or '-'} -> {self.to_status}"


class SiteReport(ActorStampedModel):
    """What the technician measured on site. One row per attempt."""

    task = models.ForeignKey(SiteTask, on_delete=models.CASCADE, related_name="reports")
    # Generated on the device. Unique, so replaying a sync is a no-op.
    client_uuid = models.UUIDField(unique=True)
    attempt = models.PositiveSmallIntegerField(default=1)

    plant_type = models.ForeignKey(
        PlantType, null=True, blank=True, on_delete=models.PROTECT, related_name="site_reports"
    )
    height = models.DecimalField(max_digits=10, decimal_places=2)
    width = models.DecimalField(max_digits=10, decimal_places=2)
    unit = models.CharField(
        max_length=4, choices=MeasurementUnit.choices, default=MeasurementUnit.M
    )
    erection_location = models.CharField(max_length=200, blank=True)
    layout_notes = models.TextField(blank=True)
    water_sample_id = models.CharField(max_length=60, blank=True)

    # Device timestamp and position, not the upload time.
    captured_at = models.DateTimeField(null=True, blank=True)
    gps_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    gps_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    submitted_at = models.DateTimeField(null=True, blank=True)
    # Review outcome. The comment is what the technician reads on the mobile app
    # before correcting and resubmitting, so it is part of the Part 2 contract.
    review_comment = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_reports",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "site_report"
        ordering = ["-attempt"]
        constraints = [
            models.UniqueConstraint(fields=["task", "attempt"], name="site_report_task_attempt"),
            models.CheckConstraint(
                condition=models.Q(height__gt=0) & models.Q(height__lte=100000),
                name="site_report_height_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(width__gt=0) & models.Q(width__lte=100000),
                name="site_report_width_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"Report for task {self.task_id} (attempt {self.attempt})"


class SitePhoto(TimeStampedModel):
    """Photo metadata. The bytes live in object storage, never in the database.

    Uploads go straight to S3 through a presigned URL, so a 4 MB photo on a
    patchy mobile connection never occupies a Django worker.
    """

    report = models.ForeignKey(SiteReport, on_delete=models.CASCADE, related_name="photos")
    client_uuid = models.UUIDField(unique=True)
    storage_key = models.CharField(max_length=300)
    taken_at = models.DateTimeField(null=True, blank=True, help_text="Device time, not upload time")
    gps_lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    gps_lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    checksum = models.CharField(max_length=64, blank=True, help_text="SHA-256 of the file")
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "site_photo"
        ordering = ["sort_order", "id"]

    def __str__(self) -> str:
        return self.storage_key
