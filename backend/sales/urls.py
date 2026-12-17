
from django.urls import path

from .authentication import login_view
from . import pos_views


urlpatterns = [
    path("login/", login_view, name="login"),

    path(
        "pos/products/",
        pos_views.product_search,
        name="pos_product_search"
    ),

    path(
        "pos/sales/",
        pos_views.start_sale,
        name="pos_start_sale"
    ),

    path(
        "pos/sales/<int:sale_id>/",
        pos_views.get_sale,
        name="pos_get_sale"
    ),

    path(
        "pos/sales/<int:sale_id>/items/",
        pos_views.add_sale_item,
        name="pos_add_sale_item"
    ),

    path(
        "pos/sales/<int:sale_id>/items/<int:item_id>/",
        pos_views.sale_item_detail,
        name="pos_sale_item_detail"
    ),

    path(
        "pos/sales/<int:sale_id>/payments/",
        pos_views.record_sale_payment,
        name="pos_record_payment"
    ),

    path(
        "pos/sales/<int:sale_id>/complete/",
        pos_views.finish_sale,
        name="pos_finish_sale"
    ),
]
