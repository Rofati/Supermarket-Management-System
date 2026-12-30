
from django.contrib import admin

from .models import Employee


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):

    list_display = (
        "employee_number",
        "full_name",
        "phone",
        "role",
        "employment_status",
        "user",
    )

    list_filter = (
        "role",
        "employment_status",
        "date_hired",
    )

    search_fields = (
        "employee_number",
        "first_name",
        "last_name",
        "other_names",
        "phone",
        "email",
        "national_id",
    )

    ordering = (
        "first_name",
        "last_name",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    fieldsets = (
        ("Employee Information", {
            "fields": (
                "employee_number",
                "first_name",
                "other_names",
                "last_name",
                "phone",
                "email",
                "national_id",
                "address",
            )
        }),

        ("Employment Details", {
            "fields": (
                "job_title",
                "role",
                "employment_status",
                "date_hired",
                "basic_salary",
                "notes",
            )
        }),

        ("System Access", {
            "fields": ("user",)
        }),

        ("Record Information", {
            "fields": (
                "created_at",
                "updated_at",
            )
        }),
    )
