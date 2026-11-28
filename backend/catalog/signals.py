"""Price history, written by a signal rather than by every caller.

pre_save rather than post_save: the old price only exists in the database until
the UPDATE lands, so it has to be read before the write.
"""

from django.db.models.signals import pre_save
from django.dispatch import receiver

from catalog.models import PriceHistory, PriceMaster


@receiver(pre_save, sender=PriceMaster, dispatch_uid="catalog.price_history")
def record_price_change(sender, instance: PriceMaster, **kwargs) -> None:
    if instance.pk is None:
        return  # a new item has no previous price to record

    previous = PriceMaster.objects.filter(pk=instance.pk).only("unit_price").first()
    if previous is None or previous.unit_price == instance.unit_price:
        return

    PriceHistory.objects.create(
        price_master_id=instance.pk,
        old_price=previous.unit_price,
        new_price=instance.unit_price,
        changed_by=instance.updated_by,
    )
