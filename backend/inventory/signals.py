
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Product, StockMovement


@receiver(post_save, sender=Product)
def record_opening_stock(sender, instance, created, **kwargs):
    if created and instance.current_stock > 0:
        StockMovement.objects.create(
            product=instance,
            movement_type="ADJUSTMENT",
            quantity=instance.current_stock,
            reference="OPENING STOCK",
            notes="Initial stock when product was registered."
        )
