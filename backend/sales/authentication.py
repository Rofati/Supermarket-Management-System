
from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response


def get_user_employee_data(user):
    """
    Return the employee profile and role associated with a user.
    The existing superuser remains the system administrator.
    """

    if user.is_superuser:
        return {
            "role": "ADMIN",
            "employee": None,
        }

    try:
        employee = user.employee_profile

        return {
            "role": employee.role,
            "employee": {
                "id": employee.id,
                "employee_number": employee.employee_number,
                "full_name": employee.full_name,
                "job_title": employee.job_title,
                "employment_status": employee.employment_status,
            },
        }

    except Exception:
        return {
            "role": "UNASSIGNED",
            "employee": None,
        }


# ============================================================
# LOGIN
# ============================================================

@api_view(["POST"])
@permission_classes([AllowAny])
def login_view(request):

    username = request.data.get("username")
    password = request.data.get("password")

    if not username or not password:
        return Response(
            {"error": "Username and password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = authenticate(
        request,
        username=username,
        password=password,
    )

    if user is None:
        return Response(
            {"error": "Invalid username or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        return Response(
            {"error": "This account is inactive."},
            status=status.HTTP_403_FORBIDDEN,
        )

    account_data = get_user_employee_data(user)

    employee = account_data["employee"]

    if employee and employee["employment_status"] != "ACTIVE":
        return Response(
            {"error": "Your employment account is not active."},
            status=status.HTTP_403_FORBIDDEN,
        )

    token, _created = Token.objects.get_or_create(user=user)

    return Response({
        "id": user.id,
        "token": token.key,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "role": account_data["role"],
        "employee": employee,
    })


# ============================================================
# LOGOUT
# ============================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):

    Token.objects.filter(user=request.user).delete()

    return Response({
        "message": "Logged out successfully."
    })


# ============================================================
# CURRENT USER PROFILE
# ============================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me_view(request):

    user = request.user

    account_data = get_user_employee_data(user)

    return Response({
        "id": user.id,
        "username": user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "role": account_data["role"],
        "employee": account_data["employee"],
    })
