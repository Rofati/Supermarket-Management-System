import uuid
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from inventory.models import Product
from .models import Sale
from .services import (
    create_sale,
    add_product_to_sale,
    update_sale_item,
    remove_sale_item,
    add_payment,
    complete_sale,
)


def error_response(message, status_code=status.HTTP_400_BAD_REQUEST):
    if isinstance(message, (list, tuple)):
        message = " ".join(str(item) for item in message)
    return Response({"error": str(message)}, status=status_code)


def sale_details(sale):
    total_paid = sum(
        (payment.amount for payment in sale.payments.all()),
        Decimal("0.00")
    )

    return {
        "id": sale.id,
        "reference": sale.reference,
        "status": sale.status,
        "cashier": sale.cashier.username if sale.cashier else None,
        "subtotal": str(sale.subtotal),
        "discount": str(sale.discount),
        "total_amount": str(sale.total_amount),
        "total_paid": str(total_paid),
        "balance": str(sale.total_amount - total_paid),
        "items": [
            {
                "id": item.id,
                "product_id": item.product_id,
                "product_name": item.product_name,
                "barcode": item.barcode,
                "quantity": str(item.quantity),
                "unit_price": str(item.unit_price),
                "line_total": str(item.line_total),
            }
            for item in sale.items.all()
        ],
        "payments": [
            {
                "id": payment.id,
                "method": payment.method,
                "amount": str(payment.amount),
                "reference": payment.reference,
            }
            for payment in sale.payments.all()
        ],
    }


def get_owned_sale(sale_id, user):
    return get_object_or_404(Sale, pk=sale_id, cashier=user)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def product_search(request):
    query = request.GET.get("q", "").strip()

    products = Product.objects.filter(is_active=True)

    if query:
        products = (
            products.filter(name__icontains=query)
            | products.filter(barcode__icontains=query)
        )

    products = products.order_by("name")[:50]

    data = []

    for product in products:
        image_url = None

        if product.image:
            image_url = request.build_absolute_uri(product.image.url)

        data.append({
            "id": product.id,
            "name": product.name,
            "barcode": product.barcode or "",
            "image": image_url,
            "selling_price": str(product.selling_price),
            "current_stock": str(product.current_stock),
            "unit": product.unit,
        })

    return Response(data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def start_sale(request):
    reference = f"SALE-{uuid.uuid4().hex[:12].upper()}"

    try:
        sale = create_sale(
            reference=reference,
            cashier=request.user
        )

        return Response(
            sale_details(sale),
            status=status.HTTP_201_CREATED
        )

    except ValidationError as exc:
        return error_response(exc)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_sale_item(request, sale_id):
    barcode = request.data.get("barcode")
    quantity = request.data.get("quantity", "1")

    if not barcode:
        return error_response("Product barcode is required.")

    try:
        quantity = Decimal(str(quantity))

        add_product_to_sale(
            sale_id=sale_id,
            barcode=barcode,
            quantity=quantity,
            cashier=request.user
        )

        sale = get_owned_sale(sale_id, request.user)
        sale.refresh_from_db()

        return Response(sale_details(sale))

    except (ValidationError, InvalidOperation) as exc:
        return error_response(exc)

    except Product.DoesNotExist:
        return error_response("Product not found.")


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def sale_item_detail(request, sale_id, item_id):
    try:
        if request.method == "PATCH":
            quantity = Decimal(str(request.data.get("quantity", "")))

            update_sale_item(
                sale_id=sale_id,
                item_id=item_id,
                quantity=quantity,
                cashier=request.user
            )

        elif request.method == "DELETE":
            remove_sale_item(
                sale_id=sale_id,
                item_id=item_id,
                cashier=request.user
            )

        sale = get_owned_sale(sale_id, request.user)
        sale.refresh_from_db()

        return Response(sale_details(sale))

    except (ValidationError, InvalidOperation) as exc:
        return error_response(exc)

    except Sale.DoesNotExist:
        return error_response(
            "Sale not found.",
            status.HTTP_404_NOT_FOUND
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def record_sale_payment(request, sale_id):
    method = request.data.get("method")
    amount = request.data.get("amount")
    reference = request.data.get("reference", "")

    try:
        add_payment(
            sale_id=sale_id,
            method=method,
            amount=amount,
            reference=reference,
            cashier=request.user
        )

        sale = get_owned_sale(sale_id, request.user)
        sale.refresh_from_db()

        return Response(sale_details(sale))

    except (ValidationError, InvalidOperation) as exc:
        return error_response(exc)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def finish_sale(request, sale_id):
    try:
        sale = complete_sale(
            sale_id=sale_id,
            cashier=request.user
        )

        sale.refresh_from_db()

        return Response(sale_details(sale))

    except ValidationError as exc:
        return error_response(exc)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_sale(request, sale_id):
    sale = get_owned_sale(sale_id, request.user)
    return Response(sale_details(sale))