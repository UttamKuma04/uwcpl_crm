"""Enquiry admin — read-mostly.

Status is not editable here on purpose: the only way to change it is the
transition() function behind the API, which writes the audit row. An admin
dropdown that bypassed that would make the audit trail a lie.
"""

from django.contrib import admin

from enquiries.models import Customer, Enquiry, EnquiryCounter, EnquiryEvent


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "contact_person", "phone", "city", "state", "created_at")
    search_fields = ("name", "contact_person", "phone", "email", "city")
    list_filter = ("state",)


class EnquiryEventInline(admin.TabularInline):
    model = EnquiryEvent
    extra = 0
    can_delete = False
    readonly_fields = ("from_status", "to_status", "actor", "comment", "created_at")

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Enquiry)
class EnquiryAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "customer",
        "status",
        "enquiry_type",
        "segment",
        "plant_type",
        "owner",
        "assigned_tl",
        "is_critical",
        "created_at",
    )
    list_filter = ("status", "segment", "enquiry_type", "is_critical", "source")
    search_fields = ("code", "customer__name", "requirement")
    list_select_related = ("customer", "plant_type", "owner", "assigned_tl")
    readonly_fields = ("code", "status", "created_at", "updated_at", "escalated_at", "closed_at")
    inlines = [EnquiryEventInline]


@admin.register(EnquiryEvent)
class EnquiryEventAdmin(admin.ModelAdmin):
    """Append-only: visible for audit, immutable by construction."""

    list_display = ("enquiry", "from_status", "to_status", "actor", "created_at")
    list_filter = ("to_status",)
    search_fields = ("enquiry__code", "comment")
    list_select_related = ("enquiry", "actor")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(EnquiryCounter)
class EnquiryCounterAdmin(admin.ModelAdmin):
    """Visible so the ID mechanism is inspectable during the walkthrough."""

    list_display = ("year", "last_value")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
