
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import (
    Q,
    Sum,
    F,
    DecimalField,
    ExpressionWrapper,
)
from django.db.models.functions import Coalesce

from rest_framework import viewsets, filters, status
from rest_framework.decorators import action
from rest_framework.parsers import (
    MultiPartParser,
    FormParser,
    JSONParser,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Category, Supplier, Product, StockMovement

from .serializers import (
    CategorySerializer,
    SupplierSerializer,
    ProductSerializer,
    StockMovementSerializer,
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
        "supplier",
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
                Q(name__icontains=search)
                | Q(barcode__icontains=search)
                | Q(category__name__icontains=search)
            )

        if category:
            queryset = queryset.filter(category_id=category)

        if active is not None:
            queryset = queryset.filter(
                is_active=active.lower() == "true"
            )

        return queryset

    @action(detail=False, methods=["get"])
    def summary(self, request):
        products = Product.objects.filter(is_active=True)

        total_products = products.count()

        low_stock = products.filter(
            current_stock__gt=0,
            current_stock__lte=F("reorder_level"),
        ).count()

        out_of_stock = products.filter(
            current_stock__lte=0,
        ).count()

        valuation_expression = ExpressionWrapper(
            F("current_stock") * F("purchase_price"),
            output_field=DecimalField(
                max_digits=24,
                decimal_places=3,
            ),
        )

        stock_valuation = products.aggregate(
            total=Coalesce(
                Sum(valuation_expression),
                Decimal("0.000"),
            )
        )["total"]

        return Response({
            "total_products": total_products,
            "low_stock": low_stock,
            "out_of_stock": out_of_stock,
            "stock_valuation": stock_valuation,
        })

    @action(detail=False, methods=["get"])
    def low_stock(self, request):
        products = self.get_queryset().filter(
            is_active=True,
            current_stock__gt=0,
            current_stock__lte=F("reorder_level"),
        )

        page = self.paginate_queryset(products)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(products, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=["get"])
    def out_of_stock(self, request):
        products = self.get_queryset().filter(
            is_active=True,
            current_stock__lte=0,
        )

        page = self.paginate_queryset(products)

        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(products, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=["post"])
    def adjust_stock(self, request, pk=None):
        action_type = request.data.get("action")

        raw_quantity = request.data.get("quantity")
        notes = str(request.data.get("notes") or "").strip()
        reference = str(request.data.get("reference") or "").strip()

        valid_actions = [
            "INCREASE",
            "DECREASE",
            "DAMAGE",
            "RETURN",
        ]

        if action_type not in valid_actions:
            return Response(
                {"error": "Invalid stock adjustment action."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            quantity = Decimal(str(raw_quantity))

            if not quantity.is_finite() or quantity <= 0:
                raise ValueError

            if quantity != quantity.quantize(Decimal("0.001")):
                raise ValueError

        except (
            TypeError,
            ValueError,
            InvalidOperation,
            ArithmeticError,
        ):
            return Response(
                {
                    "error": (
                        "Enter a valid quantity greater than zero "
                        "with no more than three decimal places."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not notes:
            return Response(
                {
                    "error": (
                        "Please provide a reason for this stock movement."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            product = Product.objects.select_for_update().filter(
                pk=pk,
                is_active=True,
            ).first()

            if product is None:
                return Response(
                    {"error": "Product not found or inactive."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if action_type in ["DECREASE", "DAMAGE"]:
                if product.current_stock < quantity:
                    return Response(
                        {
                            "error": (
                                "Insufficient stock. "
                                f"Available quantity: {product.current_stock}"
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                product.current_stock -= quantity

            else:
                product.current_stock += quantity

            product.save(update_fields=["current_stock"])

            movement_type = {
                "INCREASE": "ADJUSTMENT",
                "DECREASE": "ADJUSTMENT",
                "DAMAGE": "DAMAGE",
                "RETURN": "RETURN",
            }[action_type]

            StockMovement.objects.create(
                product=product,
                movement_type=movement_type,
                quantity=quantity,
                reference=reference,
                notes=f"{action_type}: {notes}",
            )

        return Response({
            "message": "Stock updated successfully.",
            "product": product.name,
            "current_stock": product.current_stock,
            "unit": product.unit,
        })

    @action(detail=True, methods=["get"])
    def movements(self, request, pk=None):
        product = self.get_object()

        movements = StockMovement.objects.filter(
            product=product,
        ).order_by("-created_at")

        page = self.paginate_queryset(movements)

        if page is not None:
            serializer = StockMovementSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = StockMovementSerializer(
            movements,
            many=True,
        )

        return Response(serializer.data)


class StockMovementViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = StockMovement.objects.select_related(
        "product",
    ).all().order_by("-created_at")

    serializer_class = StockMovementSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()

        product = self.request.query_params.get("product")
        movement_type = self.request.query_params.get("type")
        search = self.request.query_params.get("q")

        if product:
            queryset = queryset.filter(product_id=product)

        if movement_type:
            queryset = queryset.filter(
                movement_type=movement_type.upper(),
            )

        if search:
            queryset = queryset.filter(
                Q(product__name__icontains=search)
                | Q(product__barcode__icontains=search)
                | Q(reference__icontains=search)
                | Q(notes__icontains=search)
            )

        return queryset
