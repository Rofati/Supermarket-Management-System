
import logging
import secrets

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from employees.models import Employee
from sales.models import Sale

from .authentication import (
    MpesaAuthenticationError,
    MpesaConfigurationError,
    get_mpesa_callback_secret,
)

from .models import MpesaTransaction

from .serializers import MpesaSTKPushSerializer

from .services import (
    MpesaServiceError,
    MpesaValidationError,
    initiate_stk_push,
    process_stk_callback,
    validate_stk_amount,
)

from .reconciliation import query_stk_status


logger = logging.getLogger(__name__)

ZERO_MONEY = Decimal("0.00")


# ==========================================================
# EMPLOYEE PERMISSIONS
# ==========================================================

def get_user_role(user):
    if not user or not user.is_authenticated:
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


def _is_manager(user):
    return get_user_role(user) in (
        "ADMIN",
        "MANAGER",
    )


def _can_use_pos(user):
    return get_user_role(user) in (
        "ADMIN",
        "MANAGER",
        "CASHIER",
    )


def error_response(
    message,
    status_code=status.HTTP_400_BAD_REQUEST,
):
    if isinstance(message, ValidationError):
        message = " ".join(message.messages)

    return Response(
        {"error": str(message)},
        status=status_code,
    )


# ==========================================================
# INITIATE STK PUSH
# ==========================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def initiate_stk_push_view(request, sale_id):
    """
    Initiate an STK Push for the outstanding balance of a sale.

    The desktop application supplies only the customer's
    phone number. The backend calculates the amount.
    """

    if not _can_use_pos(request.user):
        return error_response(
            "You are not authorized to initiate M-PESA payments.",
            status.HTTP_403_FORBIDDEN,
        )

    serializer = MpesaSTKPushSerializer(
        data=request.data
    )

    if not serializer.is_valid():
        return error_response(
            serializer.errors
        )

    phone_number = serializer.validated_data["phone_number"]

    try:
        with transaction.atomic():

            try:
                sale = (
                    Sale.objects
                    .select_for_update()
                    .get(pk=sale_id)
                )

            except Sale.DoesNotExist:
                return error_response(
                    "Sale not found.",
                    status.HTTP_404_NOT_FOUND,
                )

            # Cashiers can only initiate payments for their own sales.
            if (
                not _is_manager(request.user)
                and sale.cashier_id != request.user.id
            ):
                return error_response(
                    "You are not authorized to access this sale.",
                    status.HTTP_403_FORBIDDEN,
                )

            if sale.status != "OPEN":
                return error_response(
                    "Only open sales can receive M-PESA payments."
                )

            total_paid = sale.payments.aggregate(
                total=Sum("amount")
            )["total"] or ZERO_MONEY

            outstanding = (
                sale.total_amount - total_paid
            ).quantize(Decimal("0.01"))

            if outstanding <= ZERO_MONEY:
                return error_response(
                    "This sale has already been fully paid."
                )

            try:
                validate_stk_amount(outstanding)

            except MpesaValidationError as exc:
                return error_response(exc)

            # Prevent another prompt while an earlier request
            # is still awaiting a result.
            existing = (
                MpesaTransaction.objects
                .filter(
                    sale=sale,
                    status__in=[
                        "INITIATED",
                        "PENDING",
                    ],
                )
                .order_by("-created_at")
                .first()
            )

            if existing:
                return Response(
                    {
                        "error": (
                            "An M-PESA request is already active "
                            "for this sale. Check its status before "
                            "requesting another payment."
                        ),
                        "transaction_id": existing.id,
                        "transaction_status": existing.status,
                        "amount": str(existing.amount),
                        "phone_number": existing.phone_number,
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            mpesa_transaction = MpesaTransaction.objects.create(
                sale=sale,
                phone_number=phone_number,
                amount=outstanding,
                status="INITIATED",
            )

        # Submit outside the sale database lock.
        try:
            result = initiate_stk_push(
                mpesa_transaction
            )

        except MpesaServiceError as exc:
            current = MpesaTransaction.objects.get(
                pk=mpesa_transaction.pk
            )

            return Response(
                {
                    "success": False,
                    "error": str(exc),
                    "transaction_id": current.id,
                    "transaction_status": current.status,
                    "amount": str(current.amount),
                    "phone_number": current.phone_number,
                    "requires_verification": (
                        current.status == "PENDING"
                    ),
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )

        except Exception:
            logger.exception(
                "Unexpected error while initiating M-PESA STK Push."
            )

            current = MpesaTransaction.objects.get(
                pk=mpesa_transaction.pk
            )

            return Response(
                {
                    "success": False,
                    "error": (
                        "An unexpected error occurred while "
                        "submitting the M-PESA request."
                    ),
                    "transaction_id": current.id,
                    "transaction_status": current.status,
                    "requires_verification": True,
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        current = MpesaTransaction.objects.get(
            pk=mpesa_transaction.pk
        )

        return Response(
            {
                "success": True,
                "message": result["message"],
                "transaction_id": current.id,
                "transaction_status": current.status,
                "sale_id": sale.id,
                "sale_reference": sale.reference,
                "amount": str(current.amount),
                "phone_number": current.phone_number,
                "checkout_request_id": (
                    current.checkout_request_id
                ),
            },
            status=status.HTTP_200_OK,
        )

    except ValidationError as exc:
        return error_response(exc)

    except Exception:
        logger.exception(
            "Unexpected error while creating M-PESA transaction."
        )

        return error_response(
            "Unable to create the M-PESA transaction.",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# ==========================================================
# QUERY M-PESA TRANSACTION STATUS
# ==========================================================

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def query_stk_status_view(request, transaction_id):
    """
    Manager/admin-only Safaricom STK Query.

    This endpoint does not create sales payments and does not
    independently change the final transaction status.
    """

    if not _is_manager(request.user):
        return error_response(
            "Only managers and administrators can reconcile "
            "M-PESA transactions.",
            status.HTTP_403_FORBIDDEN,
        )

    try:
        record = (
            MpesaTransaction.objects
            .select_related("sale")
            .get(pk=transaction_id)
        )

    except MpesaTransaction.DoesNotExist:
        return error_response(
            "M-PESA transaction not found.",
            status.HTTP_404_NOT_FOUND,
        )

    try:
        result = query_stk_status(
            transaction_id=record.pk
        )

        return Response(
            {
                **result,
                "transaction_id": record.pk,
                "sale_id": record.sale_id,
                "sale_reference": record.sale.reference,
                "amount": str(record.amount),
                "phone_number": record.phone_number,
            },
            status=status.HTTP_200_OK,
        )

    except MpesaValidationError as exc:
        return error_response(exc)

    except (
        MpesaConfigurationError,
        MpesaAuthenticationError,
    ):
        logger.exception(
            "M-PESA reconciliation configuration or "
            "authentication error."
        )

        return error_response(
            "M-PESA service is not configured or authentication failed.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    except MpesaServiceError as exc:
        logger.warning(
            "M-PESA reconciliation failed for transaction %s: %s",
            transaction_id,
            exc,
        )

        return error_response(
            exc,
            status.HTTP_502_BAD_GATEWAY,
        )

    except Exception:
        logger.exception(
            "Unexpected M-PESA reconciliation error "
            "for transaction %s.",
            transaction_id,
        )

        return error_response(
            "Unable to reconcile this M-PESA transaction.",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


# ==========================================================
# SAFARICOM STK CALLBACK
# ==========================================================

@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def stk_callback(request, callback_secret):
    """
    Public endpoint called by Safaricom.

    The secret URL component provides an additional barrier
    against unsolicited callback requests.

    It is not cryptographic proof of Safaricom's identity.
    """

    # Do not process callbacks until the secret is configured.
    try:
        expected_secret = get_mpesa_callback_secret()

    except MpesaConfigurationError:
        logger.error(
            "M-PESA callback rejected: callback secret is not configured."
        )

        return Response(
            {"error": "Callback endpoint is not configured."},
            status=status.HTTP_404_NOT_FOUND,
        )

    # Constant-time comparison.
    if not secrets.compare_digest(
        callback_secret,
        expected_secret,
    ):
        logger.warning(
            "M-PESA callback rejected: invalid callback secret."
        )

        return Response(
            {"error": "Not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if not isinstance(request.data, dict):
        return Response(
            {
                "ResultCode": 1,
                "ResultDesc": "Invalid callback payload.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        result = process_stk_callback(
            request.data
        )

        return Response(
            result,
            status=status.HTTP_200_OK,
        )

    except MpesaServiceError as exc:
        logger.warning(
            "M-PESA callback could not be processed: %s",
            exc,
        )

        return Response(
            {
                "ResultCode": 1,
                "ResultDesc": str(exc),
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    except Exception:
        logger.exception(
            "Unexpected error while processing M-PESA callback."
        )

        return Response(
            {
                "ResultCode": 1,
                "ResultDesc": "Callback processing failed.",
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
