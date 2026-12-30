
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Employee
from .serializers import EmployeeSerializer


User = get_user_model()

# Shared PostgreSQL advisory-lock key for employee number generation.
EMPLOYEE_NUMBER_LOCK = 61720261230


# ============================================================
# EMPLOYEE NUMBER GENERATION
# ============================================================

def get_next_employee_number():
    """
    Find the next available employee number.

    This function should be called while holding the
    employee-number advisory lock.
    """

    existing_numbers = Employee.objects.filter(
        employee_number__startswith="EMP-"
    ).values_list("employee_number", flat=True)

    highest_number = 0

    for employee_number in existing_numbers:

        suffix = employee_number.rsplit("-", 1)[-1]

        if suffix.isdigit():
            highest_number = max(
                highest_number,
                int(suffix),
            )

    return f"EMP-{highest_number + 1:03d}"


def generate_employee_number():
    """
    Generate the next available employee number safely.

    Must be called inside transaction.atomic().
    The advisory lock serializes employee registrations.
    """

    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(%s)",
            [EMPLOYEE_NUMBER_LOCK],
        )

    return get_next_employee_number()


# ============================================================
# PERMISSION HELPERS
# ============================================================

def get_employee_role(user):

    if not user or not user.is_authenticated or not user.is_active:
        return None

    if user.is_superuser:
        return "ADMIN"

    try:
        employee = user.employee_profile

    except Employee.DoesNotExist:
        return None

    if employee.employment_status != "ACTIVE":
        return None

    return employee.role


def can_manage_employees(user):
    return get_employee_role(user) in ("ADMIN", "MANAGER")


def can_create_admin(user):
    return get_employee_role(user) == "ADMIN"


def can_assign_role(user, role):

    if role == "ADMIN":
        return can_create_admin(user)

    return can_manage_employees(user)


def can_manage_employee_record(user, employee):

    if get_employee_role(user) == "ADMIN":
        return True

    if get_employee_role(user) == "MANAGER":
        return employee.role != "ADMIN"

    return False


def permission_denied():

    return Response(
        {
            "error": "You are not authorized to perform this action."
        },
        status=status.HTTP_403_FORBIDDEN,
    )


# ============================================================
# PREVIEW NEXT EMPLOYEE NUMBER
# ============================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def next_employee_number(request):

    if not can_manage_employees(request.user):
        return permission_denied()

    with transaction.atomic():

        employee_number = generate_employee_number()

    return Response({
        "employee_number": employee_number
    })


# ============================================================
# EMPLOYEE LIST AND REGISTRATION
# ============================================================

@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def employee_list_create(request):

    if not can_manage_employees(request.user):
        return permission_denied()

    # --------------------------------------------------------
    # LIST EMPLOYEES
    # --------------------------------------------------------

    if request.method == "GET":

        employees = Employee.objects.select_related(
            "user"
        ).all()

        search = request.query_params.get(
            "search", ""
        ).strip()

        role = request.query_params.get("role")

        employment_status = request.query_params.get("status")

        if search:

            employees = employees.filter(
                Q(employee_number__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(other_names__icontains=search)
                | Q(phone__icontains=search)
                | Q(email__icontains=search)
            )

        if role:
            employees = employees.filter(role=role)

        if employment_status:

            employees = employees.filter(
                employment_status=employment_status
            )

        serializer = EmployeeSerializer(
            employees,
            many=True
        )

        return Response(serializer.data)

    # --------------------------------------------------------
    # REGISTER EMPLOYEE
    # --------------------------------------------------------

    # Employee numbers are generated by the backend.
    # Any number sent by the desktop is deliberately overwritten.

    try:

        with transaction.atomic():

            employee_number = generate_employee_number()

            employee_data = request.data.copy()

            employee_data["employee_number"] = employee_number

            serializer = EmployeeSerializer(
                data=employee_data
            )

            if not serializer.is_valid():

                return Response(
                    serializer.errors,
                    status=status.HTTP_400_BAD_REQUEST,
                )

            role = serializer.validated_data.get(
                "role",
                "CASHIER",
            )

            if not can_assign_role(request.user, role):
                return permission_denied()

            employee = serializer.save()

            response_data = EmployeeSerializer(employee).data

    except IntegrityError:

        return Response(
            {
                "error": (
                    "Employee registration could not be completed. "
                    "Please try again."
                )
            },
            status=status.HTTP_409_CONFLICT,
        )

    return Response(
        response_data,
        status=status.HTTP_201_CREATED,
    )


# ============================================================
# VIEW AND UPDATE EMPLOYEE
# ============================================================

@api_view(["GET", "PUT", "PATCH"])
@permission_classes([IsAuthenticated])
def employee_detail(request, employee_id):

    if not can_manage_employees(request.user):
        return permission_denied()

    employee = get_object_or_404(
        Employee.objects.select_related("user"),
        pk=employee_id,
    )

    if request.method == "GET":

        return Response(
            EmployeeSerializer(employee).data
        )

    if not can_manage_employee_record(
        request.user,
        employee
    ):
        return permission_denied()

    if (
        employee.user_id == request.user.id
        and "role" in request.data
    ):

        return Response(
            {
                "error": "You cannot change your own system role."
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Never allow an employee number to be changed during editing.

    employee_data = request.data.copy()

    employee_data["employee_number"] = employee.employee_number

    serializer = EmployeeSerializer(
        employee,
        data=employee_data,
        partial=request.method == "PATCH",
    )

    if serializer.is_valid():

        new_role = serializer.validated_data.get(
            "role",
            employee.role,
        )

        if not can_assign_role(
            request.user,
            new_role
        ):
            return permission_denied()

        employee = serializer.save()

        if employee.user_id:

            employee.user.is_active = (
                employee.employment_status == "ACTIVE"
            )

            employee.user.save(
                update_fields=["is_active"]
            )

        return Response(
            EmployeeSerializer(employee).data
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )


# ============================================================
# CREATE EMPLOYEE LOGIN ACCOUNT
# ============================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def create_employee_account(request, employee_id):

    if not can_manage_employees(request.user):
        return permission_denied()

    employee = get_object_or_404(
        Employee.objects.select_related("user"),
        pk=employee_id,
    )

    if not can_manage_employee_record(
        request.user,
        employee
    ):
        return permission_denied()

    if employee.user_id:

        return Response(
            {
                "error": "This employee already has a login account."
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if employee.employment_status != "ACTIVE":

        return Response(
            {
                "error": "Only active employees can receive login accounts."
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    username = (
        request.data.get("username") or ""
    ).strip()

    password = request.data.get("password")

    if not username or not password:

        return Response(
            {
                "error": "Username and password are required."
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if User.objects.filter(
        username__iexact=username
    ).exists():

        return Response(
            {
                "error": "This username is already in use."
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:

        validate_password(password)

    except DjangoValidationError as exc:

        return Response(
            {
                "password": list(exc.messages)
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not can_assign_role(
        request.user,
        employee.role
    ):
        return permission_denied()

    try:

        with transaction.atomic():

            employee = Employee.objects.select_for_update().get(
                pk=employee_id
            )

            if employee.user_id:

                return Response(
                    {
                        "error": "This employee already has a login account."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if employee.employment_status != "ACTIVE":

                return Response(
                    {
                        "error": "Only active employees can receive login accounts."
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user = User.objects.create_user(
                username=username,
                email=employee.email,
                password=password,
            )

            employee.user = user

            employee.save(
                update_fields=["user", "updated_at"]
            )

    except IntegrityError:

        return Response(
            {
                "error": "The username or account details already exist."
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "message": "Employee login account created successfully.",
            "employee": EmployeeSerializer(employee).data,
            "username": user.username,
        },
        status=status.HTTP_201_CREATED,
    )


# ============================================================
# ACTIVATE / DEACTIVATE EMPLOYEE
# ============================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def toggle_employee_status(request, employee_id):

    if not can_manage_employees(request.user):
        return permission_denied()

    employee = get_object_or_404(
        Employee.objects.select_related("user"),
        pk=employee_id,
    )

    if not can_manage_employee_record(
        request.user,
        employee
    ):
        return permission_denied()

    if employee.user_id == request.user.id:

        return Response(
            {
                "error": "You cannot change your own employment status."
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    new_status = request.data.get("status")

    allowed_statuses = {
        "ACTIVE",
        "INACTIVE",
        "SUSPENDED",
        "TERMINATED",
    }

    if not new_status:

        new_status = (
            "INACTIVE"
            if employee.employment_status == "ACTIVE"
            else "ACTIVE"
        )

    new_status = str(new_status).upper()

    if new_status not in allowed_statuses:

        return Response(
            {
                "error": "Invalid employment status."
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():

        employee.employment_status = new_status

        employee.save(
            update_fields=[
                "employment_status",
                "updated_at",
            ]
        )

        if employee.user_id:

            employee.user.is_active = (
                new_status == "ACTIVE"
            )

            employee.user.save(
                update_fields=["is_active"]
            )

    return Response(
        {
            "message": "Employee status updated successfully.",
            "employee": EmployeeSerializer(employee).data,
        }
    )
