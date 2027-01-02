
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from employees.models import Employee
from inventory.models import Product
from .models import Payment, Sale
from .services import (
    add_payment,
    add_product_to_sale,
    complete_sale,
    create_sale,
    remove_sale_item,
    update_sale_item,
    void_sale,
)


# ==========================================================
# EMPLOYEE ROLE PERMISSIONS
# ==========================================================

def get_user_role(user):
    if not user or not user.is_authenticated:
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
    return get_user_role(user) in ("ADMIN", "MANAGER")


def _can_use_pos(user):
    return get_user_role(user) in (
        "ADMIN",
        "MANAGER",
        "CASHIER",
    )


def _can_view_financial_records(user):
    return get_user_role(user) in (
        "ADMIN",
        "MANAGER",
        "CASHIER",
        "ACCOUNTANT",
    )


def _can_view_all_records(user):
    return get_user_role(user) in (
        "ADMIN",
        "MANAGER",
        "ACCOUNTANT",
    )


def require_roles(request, allowed_roles):
    role = get_user_role(request.user)

    if role not in allowed_roles:
        return error_response(
            "You are not authorized to access this feature.",
            status.HTTP_403_FORBIDDEN,
        )

    return None


# ==========================================================
# GENERAL HELPERS
# ==========================================================

def error_response(message, status_code=status.HTTP_400_BAD_REQUEST):
    if isinstance(message, (list, tuple)):
        message = " ".join(str(item) for item in message)

    if isinstance(message, ValidationError):
        message = " ".join(message.messages)

    return Response(
        {"error": str(message)},
        status=status_code,
    )


def _paginate_queryset(request, queryset, default_size=25, max_size=200):
    try:
        page = max(1, int(request.GET.get("page", 1)))
    except (TypeError, ValueError):
        page = 1

    try:
        page_size = int(request.GET.get("page_size", default_size))
        page_size = max(1, min(page_size, max_size))
    except (TypeError, ValueError):
        page_size = default_size

    total = queryset.count()
    offset = (page - 1) * page_size
    items = list(queryset[offset:offset + page_size])

    has_next = offset + page_size < total
    has_prev = page > 1

    def _page_url(target_page):
        params = request.GET.copy()
        params["page"] = str(target_page)

        return request.build_absolute_uri(
            f"{request.path}?{params.urlencode()}"
        )

    return items, {
        "count": total,
        "next": _page_url(page + 1) if has_next else None,
        "previous": _page_url(page - 1) if has_prev else None,
    }


def sale_details(sale):
    payments = list(sale.payments.all())

    total_paid = sum(
        (payment.amount for payment in payments),
        Decimal("0.00"),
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
        "created_at": (
            sale.created_at.isoformat() if sale.created_at else None
        ),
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
                "amount_received": str(payment.amount_received),
                "change_due": str(payment.change_due),
                "reference": payment.reference,
                "created_at": (
                    payment.created_at.isoformat()
                    if payment.created_at else None
                ),
            }
            for payment in payments
        ],
    }


def _sale_list_row(sale):
    payments = list(sale.payments.all())

    total_paid = sum(
        (payment.amount for payment in payments),
        Decimal("0.00"),
    )

    methods = sorted({
        payment.method for payment in payments
    })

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
        "item_count": sale.items.count(),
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
        "payment_methods": ", ".join(methods) if methods else "-",
        "created_at": (
            sale.created_at.isoformat()
            if sale.created_at else None
        ),
    }


def get_owned_sale(sale_id, user, allow_manager=False):
    qs = (
        Sale.objects.select_related("cashier")
        .prefetch_related("items", "payments")
    )

    if allow_manager and _can_view_all_records(user):
        return get_object_or_404(qs, pk=sale_id)

    return get_object_or_404(
        qs,
        pk=sale_id,
        cashier=user,
    )


# ==========================================================
# PRODUCT SEARCH
# ==========================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def product_search(request):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER"),
    )
    if denied:
        return denied

    query = request.GET.get("q", "").strip()

    products = Product.objects.filter(is_active=True)

    if query:
        products = products.filter(
            Q(name__icontains=query)
            | Q(barcode__icontains=query)
        )

    products = products.order_by("name")[:50]

    data = []

    for product in products:
        image_url = (
            request.build_absolute_uri(product.image.url)
            if product.image else None
        )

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


# ==========================================================
# SALES COLLECTION
# POST = CREATE SALE WHEN FIRST PRODUCT IS ADDED
# GET  = COMPLETED SALES HISTORY ONLY
# ==========================================================

@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def sales_collection(request):

    if request.method == "POST":
        denied = require_roles(
            request,
            ("ADMIN", "MANAGER", "CASHIER"),
        )
        if denied:
            return denied

        barcode = str(
            request.data.get("barcode") or ""
        ).strip()

        quantity_value = request.data.get("quantity", "1")

        if not barcode:
            return error_response(
                "Product barcode is required."
            )

        try:
            quantity = Decimal(str(quantity_value))

            reference = (
                f"SALE-{uuid.uuid4().hex[:12].upper()}"
            )

            with transaction.atomic():
                sale = create_sale(
                    reference=reference,
                    cashier=request.user,
                )

                add_product_to_sale(
                    sale_id=sale.id,
                    barcode=barcode,
                    quantity=quantity,
                    cashier=request.user,
                )

                sale = get_owned_sale(
                    sale.id,
                    request.user,
                )

            return Response(
                sale_details(sale),
                status=status.HTTP_201_CREATED,
            )

        except (ValidationError, InvalidOperation) as exc:
            return error_response(exc)

        except Product.DoesNotExist:
            return error_response("Product not found.")

    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER", "ACCOUNTANT"),
    )
    if denied:
        return denied

    qs = (
        Sale.objects.filter(status="COMPLETED")
        .select_related("cashier")
        .prefetch_related("items", "payments")
        .order_by("-created_at")
    )

    if not _can_view_all_records(request.user):
        qs = qs.filter(cashier=request.user)

    query = request.GET.get("q", "").strip()

    if query:
        qs = qs.filter(
            Q(reference__icontains=query)
            | Q(cashier__username__icontains=query)
            | Q(payments__reference__icontains=query)
        ).distinct()

    method = request.GET.get("method", "").strip().upper()

    if method in ("CASH", "MPESA", "CARD"):
        qs = qs.filter(
            payments__method=method
        ).distinct()

    date_from = parse_date(
        request.GET.get("date_from", "").strip()
    )

    if date_from:
        qs = qs.filter(
            created_at__date__gte=date_from
        )

    date_to = parse_date(
        request.GET.get("date_to", "").strip()
    )

    if date_to:
        qs = qs.filter(
            created_at__date__lte=date_to
        )

    page_items, meta = _paginate_queryset(
        request,
        qs,
    )

    meta["results"] = [
        _sale_list_row(sale)
        for sale in page_items
    ]

    return Response(meta)


# ==========================================================
# PAYMENTS COLLECTION
# ==========================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def payments_list(request):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER", "ACCOUNTANT"),
    )
    if denied:
        return denied

    qs = (
        Payment.objects.select_related(
            "sale",
            "sale__cashier",
        )
        .order_by("-created_at")
    )

    if not _can_view_all_records(request.user):
        qs = qs.filter(
            sale__cashier=request.user
        )

    query = request.GET.get("q", "").strip()

    if query:
        qs = qs.filter(
            Q(reference__icontains=query)
            | Q(sale__reference__icontains=query)
            | Q(sale__cashier__username__icontains=query)
        )

    method = request.GET.get("method", "").strip().upper()

    if method in ("CASH", "MPESA", "CARD"):
        qs = qs.filter(method=method)

    sale_status = request.GET.get(
        "status", ""
    ).strip().upper()

    if sale_status in ("OPEN", "COMPLETED", "VOID"):
        qs = qs.filter(
            sale__status=sale_status
        )

    date_from = parse_date(
        request.GET.get("date_from", "").strip()
    )

    if date_from:
        qs = qs.filter(
            created_at__date__gte=date_from
        )

    date_to = parse_date(
        request.GET.get("date_to", "").strip()
    )

    if date_to:
        qs = qs.filter(
            created_at__date__lte=date_to
        )

    summary_qs = (
        qs if sale_status == "VOID"
        else qs.exclude(sale__status="VOID")
    )

    totals = summary_qs.aggregate(
        total_collected=Sum("amount"),
        cash_total=Sum(
            "amount",
            filter=Q(method="CASH"),
        ),
        mpesa_total=Sum(
            "amount",
            filter=Q(method="MPESA"),
        ),
        card_total=Sum(
            "amount",
            filter=Q(method="CARD"),
        ),
        payment_count=Count("id"),
    )

    page_items, meta = _paginate_queryset(
        request,
        qs,
    )

    meta["summary"] = {
        "total_collected": str(
            totals["total_collected"] or Decimal("0.00")
        ),
        "cash_total": str(
            totals["cash_total"] or Decimal("0.00")
        ),
        "mpesa_total": str(
            totals["mpesa_total"] or Decimal("0.00")
        ),
        "card_total": str(
            totals["card_total"] or Decimal("0.00")
        ),
        "payment_count": totals["payment_count"] or 0,
    }

    meta["results"] = [
        {
            "id": payment.id,
            "sale_id": payment.sale_id,
            "sale_reference": payment.sale.reference,
            "sale_status": payment.sale.status,
            "cashier": (
                payment.sale.cashier.username
                if payment.sale.cashier else "-"
            ),
            "method": payment.method,
            "amount": str(payment.amount),
            "amount_received": str(payment.amount_received),
            "change_due": str(payment.change_due),
            "reference": payment.reference or "",
            "created_at": (
                payment.created_at.isoformat()
                if payment.created_at else None
            ),
        }
        for payment in page_items
    ]

    return Response(meta)


# ==========================================================
# SALES SUMMARY
# ==========================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def sales_summary(request):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER", "ACCOUNTANT"),
    )
    if denied:
        return denied

    today = timezone.localdate()

    completed = Sale.objects.filter(
        status="COMPLETED"
    )

    payments = Payment.objects.filter(
        sale__status="COMPLETED",
    )

    if not _can_view_all_records(request.user):
        completed = completed.filter(
            cashier=request.user
        )
        payments = payments.filter(
            sale__cashier=request.user
        )

    today_sales = completed.filter(
        created_at__date=today
    )

    today_agg = today_sales.aggregate(
        revenue=Sum("total_amount"),
        count=Count("id"),
    )

    payment_agg = payments.filter(
        created_at__date=today,
    ).aggregate(
        cash=Sum(
            "amount",
            filter=Q(method="CASH"),
        ),
        mpesa=Sum(
            "amount",
            filter=Q(method="MPESA"),
        ),
        card=Sum(
            "amount",
            filter=Q(method="CARD"),
        ),
    )

    return Response({
        "today_sales": str(
            today_agg["revenue"] or Decimal("0.00")
        ),
        "today_revenue": str(
            today_agg["revenue"] or Decimal("0.00")
        ),
        "today_transactions": today_agg["count"] or 0,
        "today_cash": str(
            payment_agg["cash"] or Decimal("0.00")
        ),
        "today_mpesa": str(
            payment_agg["mpesa"] or Decimal("0.00")
        ),
        "today_card": str(
            payment_agg["card"] or Decimal("0.00")
        ),
    })


# ==========================================================
# SALES TREND
# ==========================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def sales_trend(request):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER", "ACCOUNTANT"),
    )
    if denied:
        return denied

    try:
        days = max(
            1,
            min(
                int(request.GET.get("days", 7)),
                90,
            ),
        )
    except (TypeError, ValueError):
        days = 7

    today = timezone.localdate()

    start_date = today - timedelta(
        days=days - 1
    )

    sales = Sale.objects.filter(
        status="COMPLETED",
        created_at__date__gte=start_date,
        created_at__date__lte=today,
    )

    if not _can_view_all_records(request.user):
        sales = sales.filter(
            cashier=request.user
        )

    rows = (
        sales
        .annotate(
            day=TruncDate("created_at")
        )
        .values("day")
        .annotate(
            total=Sum("total_amount"),
            count=Count("id"),
        )
    )

    by_day = {
        row["day"]: row
        for row in rows
    }

    series = []

    for offset in range(days):
        day = start_date + timedelta(
            days=offset
        )

        entry = by_day.get(day)

        series.append({
            "date": day.isoformat(),
            "label": day.strftime("%a %d"),
            "total": str(
                entry["total"]
                if entry and entry["total"]
                else Decimal("0.00")
            ),
            "transactions": (
                entry["count"] if entry else 0
            ),
        })

    return Response({
        "results": series
    })


# ==========================================================
# ADD PRODUCT TO EXISTING SALE
# ==========================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_sale_item(request, sale_id):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER"),
    )
    if denied:
        return denied

    barcode = request.data.get("barcode")

    quantity = request.data.get(
        "quantity",
        "1",
    )

    if not barcode:
        return error_response(
            "Product barcode is required."
        )

    try:
        quantity = Decimal(str(quantity))

        add_product_to_sale(
            sale_id=sale_id,
            barcode=barcode,
            quantity=quantity,
            cashier=request.user,
        )

        sale = get_owned_sale(
            sale_id,
            request.user,
        )

        return Response(
            sale_details(sale)
        )

    except (ValidationError, InvalidOperation) as exc:
        return error_response(exc)

    except Product.DoesNotExist:
        return error_response(
            "Product not found."
        )


# ==========================================================
# UPDATE OR REMOVE SALE ITEM
# ==========================================================

@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def sale_item_detail(request, sale_id, item_id):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER"),
    )
    if denied:
        return denied

    try:
        if request.method == "PATCH":
            quantity = Decimal(
                str(request.data.get("quantity", ""))
            )

            update_sale_item(
                sale_id=sale_id,
                item_id=item_id,
                quantity=quantity,
                cashier=request.user,
            )

        elif request.method == "DELETE":
            remove_sale_item(
                sale_id=sale_id,
                item_id=item_id,
                cashier=request.user,
            )

        sale = get_owned_sale(
            sale_id,
            request.user,
        )

        return Response(
            sale_details(sale)
        )

    except (ValidationError, InvalidOperation) as exc:
        return error_response(exc)

    except Sale.DoesNotExist:
        return error_response(
            "Sale not found.",
            status.HTTP_404_NOT_FOUND,
        )


# ==========================================================
# RECORD SALE PAYMENT
# ==========================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def record_sale_payment(request, sale_id):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER"),
    )
    if denied:
        return denied

    method = request.data.get("method")

    # The API now requires the actual amount received.
    # It deliberately does not fall back to the old "amount" key.
    amount_received = request.data.get("amount_received")

    reference = request.data.get("reference", "")

    if amount_received is None or str(amount_received).strip() == "":
        return error_response(
            "Amount received is required."
        )

    try:
        add_payment(
            sale_id=sale_id,
            method=method,
            amount_received=amount_received,
            reference=reference,
            cashier=request.user,
        )

        sale = get_owned_sale(
            sale_id,
            request.user,
        )

        return Response(
            sale_details(sale)
        )

    except (ValidationError, InvalidOperation) as exc:
        return error_response(exc)


# ==========================================================
# COMPLETE SALE
# ==========================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def finish_sale(request, sale_id):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER"),
    )
    if denied:
        return denied

    try:
        sale = complete_sale(
            sale_id=sale_id,
            cashier=request.user,
        )

        sale = get_owned_sale(
            sale.id,
            request.user,
            allow_manager=True,
        )

        return Response(
            sale_details(sale)
        )

    except ValidationError as exc:
        return error_response(exc)


# ==========================================================
# VOID SALE
# ==========================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def void_sale_view(request, sale_id):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER"),
    )
    if denied:
        return denied

    reason = request.data.get(
        "reason",
        "",
    )

    try:
        sale = void_sale(
            sale_id=sale_id,
            user=request.user,
            reason=reason,
        )

        sale = get_owned_sale(
            sale.id,
            request.user,
            allow_manager=True,
        )

        return Response(
            sale_details(sale)
        )

    except ValidationError as exc:
        return error_response(exc)


# ==========================================================
# GET SINGLE SALE
# ==========================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_sale(request, sale_id):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER", "ACCOUNTANT"),
    )
    if denied:
        return denied

    sale = get_owned_sale(
        sale_id,
        request.user,
        allow_manager=True,
    )

    return Response(
        sale_details(sale)
    )


# ==========================================================
# SALE RECEIPT
# ==========================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def sale_receipt_view(request, sale_id):
    denied = require_roles(
        request,
        ("ADMIN", "MANAGER", "CASHIER", "ACCOUNTANT"),
    )
    if denied:
        return denied

    sale = get_owned_sale(
        sale_id,
        request.user,
        allow_manager=True,
    )

    return Response(
        sale_details(sale)
    )
