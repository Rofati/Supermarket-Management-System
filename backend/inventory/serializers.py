
from rest_framework import serializers

from .models import Category, Supplier, Product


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
        read_only=True
    )

    supplier_name = serializers.CharField(
        source="supplier.name",
        read_only=True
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
