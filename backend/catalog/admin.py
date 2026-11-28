"""Admin screens for reference data.

This is the whole "Price Master is editable by Admin only" implementation: the
admin is staff-gated, only ADMIN users are seeded as staff, and the API has no
write path at all. Building custom CRUD screens would have bought nothing.
"""

from django.contrib import admin

from catalog.models import LostReason, PlantType, PriceHistory, PriceMaster, SourceChannel
from catalog.views import invalidate_lookups_cache


class LookupAdmin(admin.ModelAdmin):
    list_display = ("code", "label", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "label")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        invalidate_lookups_cache()

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        invalidate_lookups_cache()


@admin.register(SourceChannel)
class SourceChannelAdmin(LookupAdmin):
    list_display = ("code", "label", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")


@admin.register(PlantType)
class PlantTypeAdmin(LookupAdmin):
    pass


@admin.register(LostReason)
class LostReasonAdmin(LookupAdmin):
    pass


class PriceHistoryInline(admin.TabularInline):
    """Read-only: price history is append-only, written by a pre_save signal."""

    model = PriceHistory
    extra = 0
    can_delete = False
    readonly_fields = ("old_price", "new_price", "changed_by", "changed_at")

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(PriceMaster)
class PriceMasterAdmin(admin.ModelAdmin):
    list_display = (
        "item_code",
        "description",
        "uom",
        "unit_price",
        "gst_rate",
        "category",
        "is_active",
        "updated_at",
    )
    list_filter = ("category", "is_active", "gst_rate")
    search_fields = ("item_code", "description")
    readonly_fields = ("created_at", "updated_at", "updated_by")
    inlines = [PriceHistoryInline]

    def save_model(self, request, obj, form, change):
        # Stamped here so the pre_save signal can attribute the price change.
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(PriceHistory)
class PriceHistoryAdmin(admin.ModelAdmin):
    """Visible for audit, immutable by construction."""

    list_display = ("price_master", "old_price", "new_price", "changed_by", "changed_at")
    list_filter = ("changed_at",)
    search_fields = ("price_master__item_code",)

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
