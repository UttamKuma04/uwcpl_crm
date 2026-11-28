from django.urls import include, path
from rest_framework.routers import DefaultRouter

from enquiries.views import CustomerViewSet, EnquiryViewSet

router = DefaultRouter()
router.register("customers", CustomerViewSet, basename="customer")
router.register("enquiries", EnquiryViewSet, basename="enquiry")

urlpatterns = [path("", include(router.urls))]
