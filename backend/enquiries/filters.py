"""Enquiry list filters.

`q` is the one worth explaining: it matches customer name and Enquiry ID with a
leading wildcard, which a B-tree index cannot serve at all. The GIN trigram
index on customer.name (see enquiries/models.py) makes exactly that query
indexed instead of a sequential scan.
"""

import django_filters as filters

from catalog.models import Segment
from enquiries.models import Enquiry, EnquiryStatus, EnquiryType


class EnquiryFilter(filters.FilterSet):
    status = filters.MultipleChoiceFilter(choices=EnquiryStatus.choices)
    segment = filters.ChoiceFilter(choices=Segment.choices)
    enquiry_type = filters.ChoiceFilter(choices=EnquiryType.choices)
    source = filters.NumberFilter(field_name="source_id")
    plant_type = filters.NumberFilter(field_name="plant_type_id")
    is_critical = filters.BooleanFilter()
    created_after = filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    created_before = filters.DateFilter(field_name="created_at", lookup_expr="date__lte")
    q = filters.CharFilter(method="search", label="Customer name or Enquiry ID")

    class Meta:
        model = Enquiry
        fields = [
            "status",
            "segment",
            "enquiry_type",
            "source",
            "plant_type",
            "is_critical",
        ]

    def search(self, queryset, _name, value):
        value = value.strip()
        if not value:
            return queryset
        from django.db.models import Q

        return queryset.filter(Q(customer__name__icontains=value) | Q(code__icontains=value))
