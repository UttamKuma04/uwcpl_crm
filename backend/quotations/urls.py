from django.urls import include, path
from rest_framework.routers import DefaultRouter

from quotations.views import EnquiryQuotationCreateView, QuotationViewSet

router = DefaultRouter()
router.register("quotations", QuotationViewSet, basename="quotation")

urlpatterns = [
    path(
        "enquiries/<int:enquiry_id>/quotations/",
        EnquiryQuotationCreateView.as_view(),
        name="enquiry-quotations",
    ),
    path("", include(router.urls)),
]
