
import uuid
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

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
        message = "; ".join(str(item) for item in message)

    return Response(
        {"success": False, "error": str(message)},
        status=status_code
    )


def sale_details(sale):
    items = []

    for item in sale.items.select_related("product").all():
        items.append({
            "id": item.id,
            "product_id": item.product_id,
            "name": item.product_name,
            "barcode": item.barcode,
            "quantity": str(item.quantity),
            "unit_price": str(item.unit_price),
            "line_total": str(item.line_total),
        })

    payments = []

    for payment in sale.payments.all():
        payments.append({
            "id": payment.id,
            "method": payment.method,
            "amount": str(payment.amount),
            "reference": payment.reference,
        })

    total_paid = sum(
        (payment.amount for payment in sale.payments.all()),
        Decimal("0.00")
    )

    return {
        "id": sale.id,
        "reference": sale.reference,
        "cashier": sale.cashier.username if sale.cashier else None,
        "subtotal": str(sale.subtotal),
        "discount": str(sale.discount),
        "total_amount": str(sale.total_amount),
        "total_paid": str(total_paid),
        "balance": str(sale.total_amount - total_paid),
        "status": sale.status,
        "items": items,
        "payments": payments,
        "created_at": sale.created_at.isoformat(),
    }


def get_owned_sale(sale_id, user):
    return get_object_or_404(
        Sale,
        pk=sale_id,
        cashier=user
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def product_search(request):
    query = request.query_params.get("q", "").strip()

    if not query:
        return Response({"products": []})

    products = Product.objects.filter(
        is_active=True
    ).filter(
        name__icontains=query
    ) | Product.objects.filter(
        is_active=True,
        barcode__iexact=query
    )

    results = []

    for product in products.distinct()[:30]:
        results.append({
            "id": product.id,
            "name": product.name,
            "barcode": product.barcode or "",
            "category": product.category.name,
            "selling_price": str(product.selling_price),
            "current_stock": str(product.current_stock),
            "unit": product.unit,
            "is_low_stock": product.is_low_stock,
        })

    return Response({"products": results})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def start_sale(request):
    reference = request.data.get("reference")

    if not reference:
        reference = "SALE-" + uuid.uuid4().hex[:12].upper()

    try:
        sale = create_sale(
            reference=reference,
            cashier=request.user
        )

        return Response(
            {"success": True, "sale": sale_details(sale)},
            status=status.HTTP_201_CREATED
        )

    except ValidationError as error:
        return error_response(error.messages)

    except Exception:
        return error_response(
            "Unable to create sale.",
            status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_sale_item(request, sale_id):
    barcode = request.data.get("barcode", "").strip()
    quantity = request.data.get("quantity", "1.000")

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

        return Response({
            "success": True,
            "sale": sale_details(sale)
        })

    except (InvalidOperation, TypeError):
        return error_response("Invalid quantity.")

    except ValidationError as error:
        return error_response(error.messages)

    except Exception:
        return error_response(
            "Unable to add product to sale.",
            status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
def update_sale_item_view(request, sale_id, item_id):
    quantity = request.data.get("quantity")

    if quantity is None:
        return error_response("Quantity is required.")

    try:
        quantity = Decimal(str(quantity))

        update_sale_item(
            sale_id=sale_id,
            item_id=item_id,
            quantity=quantity,
            cashier=request.user
        )

        sale = get_owned_sale(sale_id, request.user)

        return Response({
            "success": True,
            "sale": sale_details(sale)
        })

    except (InvalidOperation, TypeError):
        return error_response("Invalid quantity.")

    except ValidationError as error:
        return error_response(error.messages)

    except Exception:
        return error_response(
            "Unable to update cart item.",
            status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def remove_sale_item_view(request, sale_id, item_id):
    try:
        remove_sale_item(
            sale_id=sale_id,
            item_id=item_id,
            cashier=request.user
        )

        sale = get_owned_sale(sale_id, request.user)

        return Response({
            "success": True,
            "message": "Cart item removed successfully.",
            "sale": sale_details(sale)
        })

    except ValidationError as error:
        return error_response(error.messages)

    except Exception:
        return error_response(
            "Unable to remove cart item.",
            status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def record_sale_payment(request, sale_id):
    method = request.data.get("method", "").upper()
    amount = request.data.get("amount")
    reference = request.data.get("reference", "")

    if amount is None or amount == "":
        return error_response("Payment amount is required.")

    try:
        amount = Decimal(str(amount))

        payment = add_payment(
            sale_id=sale_id,
            method=method,
            amount=amount,
            reference=reference,
            cashier=request.user
        )

        sale = get_owned_sale(sale_id, request.user)

        return Response({
            "success": True,
            "payment": {
                "id": payment.id,
                "method": payment.method,
                "amount": str(payment.amount),
                "reference": payment.reference,
            },
            "sale": sale_details(sale)
        })

    except (InvalidOperation, TypeError):
        return error_response("Invalid payment amount.")

    except ValidationError as error:
        return error_response(error.messages)

    except Exception:
        return error_response(
            "Unable to record payment.",
            status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def finish_sale(request, sale_id):
    try:
        sale = complete_sale(
            sale_id=sale_id,
            cashier=request.user
        )

        return Response({
            "success": True,
            "message": "Sale completed successfully.",
            "sale": sale_details(sale)
        })

    except ValidationError as error:
        return error_response(error.messages)

    except Exception:
        return error_response(
            "Unable to complete sale.",
            status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_sale(request, sale_id):
    sale = get_owned_sale(sale_id, request.user)

    return Response({
        "success": True,
        "sale": sale_details(sale)
    })
