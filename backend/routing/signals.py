"""Invalidate the routing cache the moment a rule changes.

This is what makes the walkthrough's strongest demo work: edit one rule row in
the admin, classify the next enquiry, and it lands on the new team leader with
no redeploy and no cache flush.
"""

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from routing.models import RoutingRule
from routing.services import bump_cache_version


@receiver(post_save, sender=RoutingRule, dispatch_uid="routing.invalidate_on_save")
@receiver(post_delete, sender=RoutingRule, dispatch_uid="routing.invalidate_on_delete")
def invalidate_routing_cache(sender, **kwargs) -> None:
    bump_cache_version()
