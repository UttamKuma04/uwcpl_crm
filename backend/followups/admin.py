from django.contrib import admin

from followups.models import FollowUp


@admin.register(FollowUp)
class FollowUpAdmin(admin.ModelAdmin):
    """Append-only log of remarks."""

    list_display = ("enquiry", "next_follow_up_date", "created_by", "created_at")
    list_filter = ("next_follow_up_date",)
    search_fields = ("enquiry__code", "remark")
    list_select_related = ("enquiry", "created_by")

    def has_change_permission(self, request, obj=None) -> bool:
        return False
