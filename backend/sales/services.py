
from collections import defaultdict
from decimal import (
    Decimal,
    InvalidOperation,
    ROUND_HALF_UP,
)

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from employees.models import Employee
from inventory.models import Product, StockMovement
from .models import Payment, Sale, SaleItem


MONEY_QUANT = Decimal("0.01")
ZERO_MONEY = Decimal("0.00")

VALID_PAYMENT_METHODS = {
    code for code, _label in Payment.PAYMENT_METHODS
}


def _money(value):
    try:
        return Decimal(str(value)).quantize(
            MONEY_QUANT,
            rounding=ROUND_HALF_UP,
        )
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("Invalid monetary amount.")


def _to_decimal(value, label="Value"):
    if value is None or str(value).strip() == "":
        raise ValidationError(f"{label} is required.")

    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError(f"Invalid {label.lower()}.")

    if not result.is_finite():
        raise ValidationError(f"Invalid {label.lower()}.")

    return result


def _user_role(user):
    """
    Return the business role assigned through the Employee module.

    Django's is_staff flag controls Django admin-site access.
    It should not independently grant business manager privileges.
    """
    if user is None:
        return None

    if user.is_superuser:
        return "ADMIN"

    try:
        employee = user.employee_profile
    except Employee.DoesNotExist:
        return None

    if employee.employment_status != "ACTIVE":
        return None

    return employee.role


def _is_manager(user):
    return _user_role(user) in ("ADMIN", "MANAGER")


@transaction.atomic
def create_sale(reference, cashier=None):
    reference = (reference or "").strip()

    if not reference:
        raise ValidationError("Sale reference is required.")

    if Sale.objects.filter(reference=reference).exists():
        raise ValidationError("Sale reference already exists.")

    return Sale.objects.create(
        reference=reference,
        cashier=cashier,
    )


def get_open_sale(sale_id, cashier=None):
    """
    Lock the sale before modifying its cart or payments.

    All operations affecting the same sale must acquire this
    lock first. This serializes concurrent requests involving
    the same sale.
    """
    try:
        sale = Sale.objects.select_for_update().get(pk=sale_id)
    except Sale.DoesNotExist:
        raise ValidationError("Sale not found.")

    if cashier is not None and sale.cashier_id != cashier.id:
        raise ValidationError(
            "You are not authorized to access this sale."
        )

    if sale.status != "OPEN":
        raise ValidationError("Only open sales can be edited.")

    return sale


def get_total_paid(sale):
    total = sale.payments.aggregate(
        total=Sum("amount")
    )["total"]

    return total or ZERO_MONEY


def validate_payment_balance(sale):
    total_paid = get_total_paid(sale)

    if total_paid > sale.total_amount:
        raise ValidationError(
            "Recorded payments exceed the sale total. "
            "Adjust the payments before changing the cart."
        )


def recalculate_sale(sale):
    subtotal = _money(
        sum(
            (item.line_total for item in sale.items.all()),
            ZERO_MONEY,
        )
    )

    if sale.discount < 0:
        raise ValidationError("Discount cannot be negative.")

    if sale.discount > subtotal:
        raise ValidationError("Discount cannot exceed subtotal.")

    sale.subtotal = subtotal
    sale.total_amount = _money(subtotal - sale.discount)

    sale.save(
        update_fields=["subtotal", "total_amount"]
    )

    validate_payment_balance(sale)

    return sale


@transaction.atomic
def add_product_to_sale(
    sale_id,
    barcode,
    quantity=Decimal("1.000"),
    cashier=None,
):
    sale = get_open_sale(sale_id, cashier)

    barcode = (barcode or "").strip()

    if not barcode:
        raise ValidationError("Product barcode is required.")

    try:
        product = Product.objects.select_for_update().get(
            barcode=barcode,
            is_active=True,
        )
    except Product.DoesNotExist:
        raise ValidationError("Product barcode not found.")

    quantity = _to_decimal(quantity, "Quantity")

    if quantity <= 0:
        raise ValidationError(
            "Quantity must be greater than zero."
        )

    item = sale.items.filter(
        product_id=product.id
    ).first()

    new_quantity = (
        item.quantity + quantity if item else quantity
    )

    if product.current_stock < new_quantity:
        raise ValidationError(
            f"Insufficient stock for {product.name}. "
            f"Available: {product.current_stock}"
        )

    if item:
        item.quantity = new_quantity
        item.line_total = _money(
            item.quantity * item.unit_price
        )

        item.save(
            update_fields=["quantity", "line_total"]
        )

    else:
        item = SaleItem.objects.create(
            sale=sale,
            product=product,
            product_name=product.name,
            barcode=product.barcode or "",
            quantity=quantity,
            unit_price=product.selling_price,
            line_total=_money(
                quantity * product.selling_price
            ),
        )

    recalculate_sale(sale)

    return item


@transaction.atomic
def update_sale_item(
    sale_id,
    item_id,
    quantity,
    cashier=None,
):
    sale = get_open_sale(sale_id, cashier)

    try:
        item = sale.items.get(pk=item_id)
    except SaleItem.DoesNotExist:
        raise ValidationError("Cart item not found.")

    quantity = _to_decimal(quantity, "Quantity")

    if quantity <= 0:
        raise ValidationError(
            "Quantity must be greater than zero."
        )

    try:
        product = Product.objects.select_for_update().get(
            pk=item.product_id
        )
    except Product.DoesNotExist:
        raise ValidationError(
            "The product associated with this cart item no longer exists."
        )

    if product.current_stock < quantity:
        raise ValidationError(
            f"Insufficient stock for {product.name}. "
            f"Available: {product.current_stock}"
        )

    item.quantity = quantity
    item.line_total = _money(
        quantity * item.unit_price
    )

    item.save(
        update_fields=["quantity", "line_total"]
    )

    recalculate_sale(sale)

    return item


@transaction.atomic
def remove_sale_item(
    sale_id,
    item_id,
    cashier=None,
):
    sale = get_open_sale(sale_id, cashier)

    try:
        item = sale.items.get(pk=item_id)
    except SaleItem.DoesNotExist:
        raise ValidationError("Cart item not found.")

    item.delete()

    recalculate_sale(sale)

    return sale


@transaction.atomic
def add_payment(
    sale_id,
    method,
    amount_received,
    reference="",
    cashier=None,
):
    """
    Record a payment using the actual amount received.

    CASH:
        - Amount received may exceed the outstanding balance.
        - Only the outstanding balance is applied to the sale.
        - The excess is recorded as change due.
        - Partial cash payments are supported.

    MPESA / CARD:
        - The received amount is applied in full.
        - The amount cannot exceed the outstanding balance.
        - Change due is always zero.

    Payment.amount remains the amount credited to the sale.
    Payment.amount_received records what the customer actually paid.
    Payment.change_due records any cash returned.
    """

    # Locking the sale serializes concurrent payment requests.
    sale = get_open_sale(sale_id, cashier)

    method = (method or "").strip().upper()
    reference = (reference or "").strip()

    if method not in VALID_PAYMENT_METHODS:
        raise ValidationError("Invalid payment method.")

    received = _money(
        _to_decimal(amount_received, "Amount received")
    )

    if received <= ZERO_MONEY:
        raise ValidationError(
            "Amount received must be greater than zero."
        )

    total_paid = _money(get_total_paid(sale))

    balance = _money(
        sale.total_amount - total_paid
    )

    if balance <= ZERO_MONEY:
        raise ValidationError(
            "This sale has already been fully paid."
        )

    if method == "CASH":
        # Apply only the outstanding balance.
        amount_applied = min(received, balance)

        # Return any excess cash to the customer.
        change_due = _money(
            max(received - balance, ZERO_MONEY)
        )

    else:
        # Electronic payments must match the amount credited.
        if received > balance:
            raise ValidationError(
                f"Payment exceeds outstanding balance of {balance}."
            )

        amount_applied = received
        change_due = ZERO_MONEY

    amount_applied = _money(amount_applied)

    if amount_applied <= ZERO_MONEY:
        raise ValidationError(
            "Payment applied must be greater than zero."
        )

    return Payment.objects.create(
        sale=sale,
        method=method,
        amount=amount_applied,
        amount_received=received,
        change_due=change_due,
        reference=reference,
    )


def _get_product_quantities(items):
    """
    Aggregate sale item quantities by product.

    This ensures stock is validated against the total quantity
    required for each product, even if duplicate lines exist.
    """
    quantities = defaultdict(lambda: Decimal("0.000"))

    for item in items:
        quantities[item.product_id] += item.quantity

    return quantities


@transaction.atomic
def complete_sale(sale_id, cashier=None):
    """
    Complete a sale safely when multiple cashiers are operating.

    Lock order:
        1. Sale
        2. Products in ascending product ID order

    Stock deductions, stock movements and sale status changes
    happen inside one atomic database transaction.
    """
    sale = get_open_sale(sale_id, cashier)

    items = list(
        sale.items.select_related("product").order_by(
            "product_id"
        )
    )

    if not items:
        raise ValidationError(
            "Cannot complete an empty sale."
        )

    recalculate_sale(sale)

    total_paid = get_total_paid(sale)

    if total_paid < sale.total_amount:
        raise ValidationError(
            f"Insufficient payment. "
            f"Balance: {_money(sale.total_amount - total_paid)}"
        )

    if total_paid > sale.total_amount:
        raise ValidationError(
            "Payment exceeds sale total."
        )

    quantities = _get_product_quantities(items)

    product_ids = sorted(quantities.keys())

    # Lock every product in a consistent order.
    locked_products = list(
        Product.objects.select_for_update()
        .filter(pk__in=product_ids)
        .order_by("pk")
    )

    products = {
        product.pk: product
        for product in locked_products
    }

    # Validate ALL required stock before deducting ANY stock.
    for product_id, required_quantity in quantities.items():
        product = products.get(product_id)

        if product is None:
            raise ValidationError(
                "A product in this sale could not be found."
            )

        if product.current_stock < required_quantity:
            raise ValidationError(
                f"Insufficient stock for {product.name}. "
                f"Available: {product.current_stock}, "
                f"Required: {required_quantity}."
            )

    # All products passed validation. Now deduct stock.
    movements = []

    for product_id in product_ids:
        product = products[product_id]
        quantity = quantities[product_id]

        product.current_stock -= quantity

        product.save(
            update_fields=["current_stock"]
        )

        movements.append(
            StockMovement(
                product=product,
                movement_type="SALE",
                quantity=quantity,
                reference=sale.reference,
                notes="Stock deducted from completed sale.",
            )
        )

    StockMovement.objects.bulk_create(movements)

    sale.status = "COMPLETED"

    sale.save(
        update_fields=["status"]
    )

    return sale


@transaction.atomic
def void_sale(sale_id, user=None, reason=""):
    try:
        sale = Sale.objects.select_for_update().get(
            pk=sale_id
        )
    except Sale.DoesNotExist:
        raise ValidationError("Sale not found.")

    if sale.status == "VOID":
        raise ValidationError(
            "This sale has already been voided."
        )

    is_manager = _is_manager(user)

    if sale.status == "COMPLETED" and not is_manager:
        raise ValidationError(
            "Only managers or administrators can void "
            "a completed sale."
        )

    if sale.status == "OPEN" and user is not None:
        if not is_manager and sale.cashier_id != user.id:
            raise ValidationError(
                "You are not authorized to void this sale."
            )

    if sale.status == "COMPLETED":
        notes = (
            (reason or "").strip()
            or "Stock restored from voided sale."
        )

        items = list(
            sale.items.order_by("product_id")
        )

        quantities = _get_product_quantities(items)

        product_ids = sorted(quantities.keys())

        locked_products = list(
            Product.objects.select_for_update()
            .filter(pk__in=product_ids)
            .order_by("pk")
        )

        products = {
            product.pk: product
            for product in locked_products
        }

        movements = []

        for product_id in product_ids:
            product = products.get(product_id)

            if product is None:
                raise ValidationError(
                    "A product in this sale could not be found."
                )

            quantity = quantities[product_id]

            product.current_stock += quantity

            product.save(
                update_fields=["current_stock"]
            )

            movements.append(
                StockMovement(
                    product=product,
                    movement_type="RETURN",
                    quantity=quantity,
                    reference=sale.reference,
                    notes=notes,
                )
            )

        StockMovement.objects.bulk_create(movements)

    sale.status = "VOID"

    sale.save(
        update_fields=["status"]
    )

    return sale
