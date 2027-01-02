
from django.urls import path

from . import views


app_name = "mpesa"


urlpatterns = [
    # Cashier initiates an STK Push for an open sale.
    path(
        "stk-push/<int:sale_id>/",
        views.initiate_stk_push_view,
        name="stk_push",
    ),

    # Manager/admin checks an existing STK transaction.
    path(
        "transactions/<int:transaction_id>/query/",
        views.query_stk_status_view,
        name="stk_query",
    ),

    # Safaricom callback protected by a secret URL component.
    path(
        "callback/<str:callback_secret>/",
        views.stk_callback,
        name="stk_callback",
    ),
]
