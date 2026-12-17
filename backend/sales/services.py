
from decimal import Decimal
from django.db import transaction
from django.core.exceptions import ValidationError

from .models import Sale, SaleItem, Payment
from inventory.models import Product, StockMovement


@transaction.atomic
def create_sale(reference, cashier=None):
    if Sale.objects.filter(reference=reference).exists():
        raise ValidationError("Sale reference already exists.")

    return Sale.objects.create(
        reference=reference,
        cashier=cashier
    )


def get_open_sale(sale_id, cashier=None):
    try:
        sale = Sale.objects.select_for_update().get(pk=sale_id)
    except Sale.DoesNotExist:
        raise ValidationError("Sale not found.")

    if cashier is not None and sale.cashier_id != cashier.id:
        raise ValidationError("You are not authorized to access this sale.")

    if sale.status != "OPEN":
        raise ValidationError("Only open sales can be edited.")

    return sale


def get_total_paid(sale):
    return sum(
        (payment.amount for payment in sale.payments.all()),
        Decimal("0.00")
    )


def validate_payment_balance(sale):
    total_paid = get_total_paid(sale)

    if total_paid > sale.total_amount:
        raise ValidationError(
            "This change would make recorded payments exceed the sale total. "
            "Adjust the payments before changing the cart."
        )


def recalculate_sale(sale):
    subtotal = sum(
        (item.line_total for item in sale.items.all()),
        Decimal("0.00")
    )

    if sale.discount < 0:
        raise ValidationError("Discount cannot be negative.")

    if sale.discount > subtotal:
        raise ValidationError("Discount cannot exceed subtotal.")

    sale.subtotal = subtotal
    sale.total_amount = subtotal - sale.discount

    sale.save(update_fields=[
        "subtotal",
        "total_amount"
    ])

    validate_payment_balance(sale)

    return sale


@transaction.atomic
def add_product_to_sale(
    sale_id,
    barcode,
    quantity=Decimal("1.000"),
    cashier=None
):
    sale = get_open_sale(sale_id, cashier)

    try:
        product = Product.objects.select_for_update().get(
            barcode=barcode,
            is_active=True
        )
    except Product.DoesNotExist:
        raise ValidationError("Product barcode not found.")

    quantity = Decimal(str(quantity))

    if quantity <= 0:
        raise ValidationError("Quantity must be greater than zero.")

    item = sale.items.filter(product=product).first()

    new_quantity = quantity

    if item:
        new_quantity += item.quantity

    if product.current_stock < new_quantity:
        raise ValidationError(
            f"Insufficient stock for {product.name}. "
            f"Available: {product.current_stock}"
        )

    if item:
        item.quantity = new_quantity
        item.line_total = item.quantity * item.unit_price
        item.save(update_fields=["quantity", "line_total"])
    else:
        item = SaleItem.objects.create(
            sale=sale,
            product=product,
            product_name=product.name,
            barcode=product.barcode or "",
            quantity=quantity,
            unit_price=product.selling_price,
            line_total=quantity * product.selling_price
        )

    recalculate_sale(sale)

    return item


@transaction.atomic
def update_sale_item(
    sale_id,
    item_id,
    quantity,
    cashier=None
):
    sale = get_open_sale(sale_id, cashier)

    try:
        item = sale.items.select_related("product").get(pk=item_id)
    except SaleItem.DoesNotExist:
        raise ValidationError("Cart item not found.")

    quantity = Decimal(str(quantity))

    if quantity <= 0:
        raise ValidationError("Quantity must be greater than zero.")

    product = Product.objects.select_for_update().get(
        pk=item.product_id
    )

    if product.current_stock < quantity:
        raise ValidationError(
            f"Insufficient stock for {product.name}. "
            f"Available: {product.current_stock}"
        )

    old_quantity = item.quantity
    old_line_total = item.line_total

    item.quantity = quantity
    item.line_total = quantity * item.unit_price
    item.save(update_fields=["quantity", "line_total"])

    try:
        recalculate_sale(sale)
    except ValidationError:
        item.quantity = old_quantity
        item.line_total = old_line_total
        item.save(update_fields=["quantity", "line_total"])
        raise

    return item


@transaction.atomic
def remove_sale_item(
    sale_id,
    item_id,
    cashier=None
):
    sale = get_open_sale(sale_id, cashier)

    try:
        item = sale.items.get(pk=item_id)
    except SaleItem.DoesNotExist:
        raise ValidationError("Cart item not found.")

    old_line_total = item.line_total

    item.delete()

    try:
        recalculate_sale(sale)
    except ValidationError:
        # Restore the item if removing it creates a payment conflict.
        raise

    return sale


@transaction.atomic
def add_payment(
    sale_id,
    method,
    amount,
    reference="",
    cashier=None
):
    sale = get_open_sale(sale_id, cashier)

    amount = Decimal(str(amount))

    if amount <= 0:
        raise ValidationError("Payment must be greater than zero.")

    if method not in ["CASH", "MPESA", "CARD"]:
        raise ValidationError("Invalid payment method.")

    total_paid = get_total_paid(sale)
    balance = sale.total_amount - total_paid

    if amount > balance:
        raise ValidationError(
            f"Payment exceeds outstanding balance of {balance}."
        )

    return Payment.objects.create(
        sale=sale,
        method=method,
        amount=amount,
        reference=reference
    )


@transaction.atomic
def complete_sale(sale_id, cashier=None):
    sale = get_open_sale(sale_id, cashier)

    items = list(
        sale.items.select_related("product")
    )

    if not items:
        raise ValidationError("Cannot complete an empty sale.")

    recalculate_sale(sale)

    total_paid = get_total_paid(sale)

    if total_paid < sale.total_amount:
        raise ValidationError(
            f"Insufficient payment. "
            f"Balance: {sale.total_amount - total_paid}"
        )

    if total_paid > sale.total_amount:
        raise ValidationError("Payment exceeds sale total.")

    for item in items:
        product = Product.objects.select_for_update().get(
            pk=item.product_id
        )

        if product.current_stock < item.quantity:
            raise ValidationError(
                f"Insufficient stock for {product.name}."
            )

        product.current_stock -= item.quantity

        product.save(update_fields=["current_stock"])

        StockMovement.objects.create(
            product=product,
            movement_type="SALE",
            quantity=item.quantity,
            reference=sale.reference,
            notes="Stock deducted from completed sale."
        )

    sale.status = "COMPLETED"
    sale.save(update_fields=["status"])

    return sale
