"""Keep the dashboard honest.

The dashboard is cached for 60 seconds, which is fine for a number that moves
slowly — but a reviewer who creates an enquiry and then opens the dashboard
should see it immediately, so a save bumps the cache version.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from dashboard.services import invalidate_summary_cache
from enquiries.models import Enquiry


@receiver(post_save, sender=Enquiry, dispatch_uid="enquiries.invalidate_dashboard")
def invalidate_dashboard_cache(sender, **kwargs) -> None:
    invalidate_summary_cache()
