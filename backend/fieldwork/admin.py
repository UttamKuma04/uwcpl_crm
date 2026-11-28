from django.contrib import admin

from fieldwork.models import SitePhoto, SiteReport, SiteTask, TaskEvent


class TaskEventInline(admin.TabularInline):
    model = TaskEvent
    extra = 0
    can_delete = False
    readonly_fields = ("from_status", "to_status", "actor", "comment", "created_at")

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(SiteTask)
class SiteTaskAdmin(admin.ModelAdmin):
    list_display = ("id", "enquiry", "assigned_to", "assigned_by", "status", "due_date")
    list_filter = ("status",)
    search_fields = ("enquiry__code", "assigned_to__full_name")
    list_select_related = ("enquiry", "assigned_to", "assigned_by")
    readonly_fields = ("status", "started_at", "submitted_at", "created_at", "updated_at")
    inlines = [TaskEventInline]


class SitePhotoInline(admin.TabularInline):
    model = SitePhoto
    extra = 0
    readonly_fields = ("client_uuid", "storage_key", "taken_at", "checksum")


@admin.register(SiteReport)
class SiteReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "task",
        "attempt",
        "height",
        "width",
        "unit",
        "reviewed_by",
        "reviewed_at",
    )
    list_filter = ("unit", "attempt")
    search_fields = ("task__enquiry__code", "water_sample_id")
    list_select_related = ("task", "reviewed_by")
    inlines = [SitePhotoInline]
