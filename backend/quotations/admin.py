from django.contrib import admin

from quotations.models import Quotation, QuotationItem


class QuotationItemInline(admin.TabularInline):
    """Read-only: the snapshot columns must never be edited after the fact.

    Editing a sent quotation's line would make the customer's PDF and the
    database disagree. A change is a new version, which is a new row.
    """

    model = QuotationItem
    extra = 0
    can_delete = False
    readonly_fields = tuple(f.name for f in QuotationItem._meta.fields if f.name not in ("id",))

    def has_add_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = (
        "enquiry",
        "version",
        "status",
        "subtotal",
        "tax_total",
        "grand_total",
        "created_by",
        "created_at",
    )
    list_filter = ("status", "version")
    search_fields = ("enquiry__code", "enquiry__customer__name")
    list_select_related = ("enquiry", "created_by")
    readonly_fields = (
        "enquiry",
        "version",
        "subtotal",
        "tax_total",
        "grand_total",
        "sent_at",
        "pdf_key",
        "created_by",
        "created_at",
        "updated_at",
    )
    inlines = [QuotationItemInline]
