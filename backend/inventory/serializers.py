
from rest_framework import serializers

from .models import Category, Supplier, Product, StockMovement


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "description",
        ]


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = [
            "id",
            "name",
            "contact_person",
            "phone",
            "email",
            "address",
        ]


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(
        source="category.name",
        read_only=True,
    )

    supplier_name = serializers.CharField(
        source="supplier.name",
        read_only=True,
    )

    is_low_stock = serializers.ReadOnlyField()

    class Meta:
        model = Product

        fields = [
            "id",
            "name",
            "barcode",
            "category",
            "category_name",
            "supplier",
            "supplier_name",
            "purchase_price",
            "selling_price",
            "tax_category",
            "tax_rate",
            "price_includes_tax",
            "current_stock",
            "reorder_level",
            "unit",
            "is_active",
            "is_low_stock",
            "image",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
        ]

    def get_fields(self):
        fields = super().get_fields()

        # Opening stock can be entered when creating a product.
        # Subsequent stock changes must go through Inventory.
        if self.instance is not None:
            fields["current_stock"].read_only = True

        return fields


class StockMovementSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(
        source="product.name",
        read_only=True,
    )

    product_barcode = serializers.CharField(
        source="product.barcode",
        read_only=True,
    )

    product_unit = serializers.CharField(
        source="product.unit",
        read_only=True,
    )

    class Meta:
        model = StockMovement

        fields = [
            "id",
            "product",
            "product_name",
            "product_barcode",
            "product_unit",
            "movement_type",
            "quantity",
            "reference",
            "notes",
            "created_at",
        ]

        read_only_fields = [
            "id",
            "product",
            "product_name",
            "product_barcode",
            "product_unit",
            "movement_type",
            "quantity",
            "reference",
            "notes",
            "created_at",
        ]
