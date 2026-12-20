from django.urls import path

from .authentication import login_view, logout_view, me_view
from . import pos_views


urlpatterns = [
    # Authentication
    path("login/", login_view, name="login"),
    path("logout/", logout_view, name="logout"),
    path("me/", me_view, name="me"),

    # POS products & payments ledger
    path(
        "pos/products/",
        pos_views.product_search,
        name="pos_product_search",
    ),
    path(
        "pos/payments/",
        pos_views.payments_list,
        name="pos_payments_list",
    ),

    # POS sales collection & analytics
    path(
        "pos/sales/",
        pos_views.sales_collection,
        name="pos_sales",
    ),
    path(
        "pos/sales/summary/",
        pos_views.sales_summary,
        name="pos_sales_summary",
    ),
    path(
        "pos/sales/trend/",
        pos_views.sales_trend,
        name="pos_sales_trend",
    ),

    # Single sale operations
    path(
        "pos/sales/<int:sale_id>/",
        pos_views.get_sale,
        name="pos_get_sale",
    ),
    path(
        "pos/sales/<int:sale_id>/items/",
        pos_views.add_sale_item,
        name="pos_add_sale_item",
    ),
    path(
        "pos/sales/<int:sale_id>/items/<int:item_id>/",
        pos_views.sale_item_detail,
        name="pos_sale_item_detail",
    ),
    path(
        "pos/sales/<int:sale_id>/payments/",
        pos_views.record_sale_payment,
        name="pos_record_payment",
    ),
    path(
        "pos/sales/<int:sale_id>/complete/",
        pos_views.finish_sale,
        name="pos_finish_sale",
    ),
    path(
        "pos/sales/<int:sale_id>/void/",
        pos_views.void_sale_view,
        name="pos_void_sale",
    ),
    path(
        "pos/sales/<int:sale_id>/receipt/",
        pos_views.sale_receipt_view,
        name="pos_sale_receipt",
    ),
]