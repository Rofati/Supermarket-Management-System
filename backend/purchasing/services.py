
from django.db import transaction
from django.core.exceptions import ValidationError

from .models import Purchase
from inventory.models import StockMovement


@transaction.atomic
def receive_purchase(purchase_id):
    purchase = Purchase.objects.select_for_update().get(
        pk=purchase_id
    )

    if purchase.status != "DRAFT":
        raise ValidationError(
            "Only draft purchases can be received."
        )

    items = list(purchase.items.select_related("product"))

    if not items:
        raise ValidationError(
            "Cannot receive a purchase without items."
        )

    for item in items:
        product = item.product

        product.current_stock += item.quantity
        product.save(update_fields=["current_stock"])

        StockMovement.objects.create(
            product=product,
            movement_type="PURCHASE",
            quantity=item.quantity,
            reference=purchase.reference,
            notes="Stock received from supplier purchase."
        )

    purchase.status = "RECEIVED"
    purchase.save(update_fields=["status"])

    return purchase
