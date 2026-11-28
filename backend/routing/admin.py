"""Routing rule CRUD, Admin only, through the Django admin.

A custom screen for this would have cost half a day and earned nothing: the
admin already gives filtering, validation and an audit log of who changed what.
"""

from django.contrib import admin

from routing.models import RoutingRule


@admin.register(RoutingRule)
class RoutingRuleAdmin(admin.ModelAdmin):
    list_display = (
        "segment",
        "plant_type",
        "assign_to_role",
        "assign_to_user",
        "priority",
        "is_active",
        "valid_from",
        "valid_to",
    )
    list_filter = ("segment", "assign_to_role", "is_active")
    list_editable = ("assign_to_user", "priority", "is_active")
    search_fields = ("segment", "plant_type__code", "assign_to_user__full_name")
    autocomplete_fields = ("assign_to_user",)
    list_select_related = ("plant_type", "assign_to_user")
