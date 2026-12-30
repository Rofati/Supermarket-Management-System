
from rest_framework import serializers

from .models import Employee


class EmployeeSerializer(serializers.ModelSerializer):

    full_name = serializers.ReadOnlyField()
    has_login = serializers.ReadOnlyField()

    class Meta:
        model = Employee

        fields = [
            "id",
            "employee_number",
            "first_name",
            "last_name",
            "other_names",
            "full_name",
            "phone",
            "email",
            "national_id",
            "address",
            "job_title",
            "role",
            "user",
            "employment_status",
            "date_hired",
            "basic_salary",
            "notes",
            "has_login",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "user",
            "created_at",
            "updated_at",
        ]

    def validate_employee_number(self, value):
        return value.strip().upper()

    def validate_email(self, value):
        return value.strip().lower()
