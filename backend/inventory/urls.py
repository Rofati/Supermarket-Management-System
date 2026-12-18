
from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    CategoryViewSet,
    SupplierViewSet,
    ProductViewSet,
    StockMovementViewSet,
)


router = DefaultRouter()

router.register("products", ProductViewSet, basename="products")
router.register("categories", CategoryViewSet, basename="categories")
router.register("suppliers", SupplierViewSet, basename="suppliers")
router.register("movements", StockMovementViewSet, basename="movements")


urlpatterns = [
    path("", include(router.urls)),
]
