
from django.contrib import admin
from .models import Category, Supplier, Product, StockMovement


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "description")
    search_fields = ("name",)


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("name", "contact_person", "phone", "email")
    search_fields = ("name", "phone", "contact_person")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "barcode",
        "category",
        "purchase_price",
        "selling_price",
        "current_stock",
        "is_active",
    )
    search_fields = ("name", "barcode")
    list_filter = ("category", "is_active")
    list_editable = ("is_active",)


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = (
        "product",
        "movement_type",
        "quantity",
        "reference",
        "created_at",
    )
    list_filter = ("movement_type", "created_at")
    search_fields = ("product__name", "reference")
