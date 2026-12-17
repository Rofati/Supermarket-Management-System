from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django.db.models import Q

from rest_framework import viewsets, filters
from rest_framework.permissions import IsAuthenticated

from .models import Category, Supplier, Product
from .serializers import (
    CategorySerializer,
    SupplierSerializer,
    ProductSerializer,
)


class CategoryViewSet(viewsets.ModelViewSet):

    queryset = Category.objects.all().order_by("name")
    serializer_class = CategorySerializer
    permission_classes = [IsAuthenticated]


class SupplierViewSet(viewsets.ModelViewSet):

    queryset = Supplier.objects.all().order_by("name")
    serializer_class = SupplierSerializer
    permission_classes = [IsAuthenticated]


class ProductViewSet(viewsets.ModelViewSet):

    queryset = Product.objects.select_related(
        "category",
        "supplier"
    ).all().order_by("-created_at")

    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [
    MultiPartParser,
    FormParser,
    JSONParser,
]

    filter_backends = [filters.OrderingFilter]

    ordering_fields = [
        "name",
        "selling_price",
        "purchase_price",
        "current_stock",
        "created_at",
    ]

    def get_queryset(self):

        queryset = super().get_queryset()

        search = self.request.query_params.get("q")
        category = self.request.query_params.get("category")
        active = self.request.query_params.get("active")

        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) |
                Q(barcode__icontains=search) |
                Q(category__name__icontains=search)
            )

        if category:
            queryset = queryset.filter(
                category_id=category
            )

        if active is not None:
            queryset = queryset.filter(
                is_active=active.lower() == "true"
            )

        return queryset
