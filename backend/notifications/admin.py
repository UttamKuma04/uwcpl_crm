from django.contrib import admin

from notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Read-only view of the outbox, so delivery state is inspectable."""

    list_display = ("subject", "recipient", "channel", "status", "attempts", "sent_at")
    list_filter = ("status", "channel")
    search_fields = ("subject", "recipient__email")
    readonly_fields = tuple(f.name for f in Notification._meta.fields)

    def has_add_permission(self, request) -> bool:
        return False
