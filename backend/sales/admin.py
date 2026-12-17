
from django.contrib import admin
from .models import Sale, SaleItem, Payment


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):

    list_display = (
        "reference",
        "cashier",
        "subtotal",
        "discount",
        "total_amount",
        "status",
        "created_at",
    )

    search_fields = ("reference",)

    list_filter = (
        "status",
        "created_at",
    )

    inlines = [
        SaleItemInline,
        PaymentInline,
    ]


@admin.register(SaleItem)
class SaleItemAdmin(admin.ModelAdmin):

    list_display = (
        "sale",
        "product_name",
        "quantity",
        "unit_price",
        "line_total",
    )

    search_fields = (
        "sale__reference",
        "product_name",
        "barcode",
    )


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):

    list_display = (
        "sale",
        "method",
        "amount",
        "reference",
        "created_at",
    )

    list_filter = ("method", "created_at")
