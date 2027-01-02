from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static


urlpatterns = [
    # Django Administration
    path("admin/", admin.site.urls),

    # Authentication and POS API
    path("api/auth/", include("sales.urls")),

    # Inventory Management API
    path("api/inventory/", include("inventory.urls")),

    # Employee Management API
    path("api/employees/", include("employees.urls")),

    # M-PESA Integration API
    path("api/mpesa/", include("mpesa.urls")),
]


# Serve uploaded media files during development
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )