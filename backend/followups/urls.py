from django.urls import path

from followups.views import DueFollowUpsView, EnquiryFollowUpView

urlpatterns = [
    path("followups/due/", DueFollowUpsView.as_view(), name="followups-due"),
    path(
        "enquiries/<int:enquiry_id>/followups/",
        EnquiryFollowUpView.as_view(),
        name="enquiry-followups",
    ),
]
