
from django.urls import path

from . import views


urlpatterns = [
    path(
        "next-number/",
        views.next_employee_number,
        name="employee-next-number",
    ),

    path(
        "",
        views.employee_list_create,
        name="employee-list-create",
    ),

    path(
        "<int:employee_id>/",
        views.employee_detail,
        name="employee-detail",
    ),

    path(
        "<int:employee_id>/create-account/",
        views.create_employee_account,
        name="employee-create-account",
    ),

    path(
        "<int:employee_id>/toggle-status/",
        views.toggle_employee_status,
        name="employee-toggle-status",
    ),
]
