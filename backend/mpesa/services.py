import base64
import re

from decimal import Decimal, InvalidOperation

import requests

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from sales.models import Payment, Sale
from sales.services import complete_sale

from .authentication import (
    get_access_token,
    get_mpesa_configuration,
)

from .models import MpesaTransaction


ZERO_MONEY = Decimal("0.00")
MONEY_QUANT = Decimal("0.01")


class MpesaServiceError(Exception):
    """Base exception for M-PESA service errors."""


class MpesaValidationError(MpesaServiceError):
    """Raised when an STK request contains invalid data."""


class MpesaAPIError(MpesaServiceError):
    """Raised when Safaricom rejects or cannot confirm a request."""


# ==========================================================
# PHONE NUMBER AND AMOUNT VALIDATION
# ==========================================================

def normalize_phone_number(phone_number):
    """
    Normalize Kenyan mobile numbers to 254XXXXXXXXX.

    Accepted examples:
        0712345678
        0112345678
        254712345678
        +254712345678
    """

    if not phone_number:
        raise MpesaValidationError(
            "Customer phone number is required."
        )

    phone = re.sub(
        r"[\s\-()]",
        "",
        str(phone_number).strip(),
    )

    if phone.startswith("+"):
        phone = phone[1:]

    if phone.startswith("0"):
        phone = "254" + phone[1:]

    if not re.fullmatch(r"254[17]\d{8}", phone):
        raise MpesaValidationError(
            "Enter a valid Kenyan mobile number. "
            "Example: 0712345678."
        )

    return phone


def validate_stk_amount(amount):
    """
    Daraja STK Push accepts whole-number KSh amounts.

    Decimal amounts are rejected rather than silently rounded.
    """

    try:
        value = Decimal(str(amount))

    except (InvalidOperation, TypeError, ValueError):
        raise MpesaValidationError(
            "Invalid M-PESA payment amount."
        )

    if not value.is_finite() or value <= ZERO_MONEY:
        raise MpesaValidationError(
            "M-PESA payment amount must be greater than zero."
        )

    if value != value.to_integral_value():
        raise MpesaValidationError(
            "M-PESA STK Push requires a whole KSh amount. "
            "The outstanding balance contains cents."
        )

    return int(value)


def _money(value):
    try:
        return Decimal(str(value)).quantize(MONEY_QUANT)
    except (InvalidOperation, TypeError, ValueError):
        raise MpesaValidationError(
            "Invalid monetary amount."
        )


# ==========================================================
# DARJA PASSWORD AND REQUEST HELPERS
# ==========================================================

def generate_password(shortcode, passkey, timestamp):
    raw_password = (
        f"{shortcode}{passkey}{timestamp}"
    )

    return base64.b64encode(
        raw_password.encode("utf-8")
    ).decode("utf-8")


def _safe_account_reference(sale_reference):
    reference = re.sub(
        r"[^A-Za-z0-9]",
        "",
        str(sale_reference),
    )

    return reference[:12] or "RASALE"


def _save_transaction(transaction_record, fields):
    transaction_record.save(
        update_fields=fields + ["updated_at"]
    )


# ==========================================================
# STK PUSH INITIATION
# ==========================================================

def initiate_stk_push(transaction_record):
    """
    Submit one STK Push request.

    The transaction is claimed in the database BEFORE the
    external HTTP request. This prevents two concurrent calls
    from submitting two prompts for the same transaction.

    A network timeout is treated as an unknown outcome.
    It is never automatically retried.
    """

    if not isinstance(
        transaction_record,
        MpesaTransaction,
    ):
        raise MpesaValidationError(
            "A valid M-PESA transaction is required."
        )

    # Validate configuration and prepare the request first.
    config = get_mpesa_configuration()

    phone_number = normalize_phone_number(
        transaction_record.phone_number
    )

    amount = validate_stk_amount(
        transaction_record.amount
    )

    access_token = get_access_token()

    timestamp = timezone.localtime().strftime(
        "%Y%m%d%H%M%S"
    )

    shortcode = config["shortcode"]

    password = generate_password(
        shortcode,
        config["passkey"],
        timestamp,
    )

    account_reference = _safe_account_reference(
        transaction_record.sale.reference
    )

    transaction_description = (
        f"Sale {account_reference}"
    )[:13]

    payload = {
        "BusinessShortCode": shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": config["transaction_type"],
        "Amount": amount,
        "PartyA": phone_number,
        "PartyB": shortcode,
        "PhoneNumber": phone_number,
        "CallBackURL": config["callback_url"],
        "AccountReference": account_reference,
        "TransactionDesc": transaction_description,
    }

    request_url = (
        f"{config['base_url']}"
        "/mpesa/stkpush/v1/processrequest"
    )

    # Atomically claim this transaction.
    with transaction.atomic():
        try:
            locked_transaction = (
                MpesaTransaction.objects
                .select_for_update()
                .select_related("sale")
                .get(pk=transaction_record.pk)
            )
        except MpesaTransaction.DoesNotExist:
            raise MpesaValidationError(
                "M-PESA transaction no longer exists."
            )

        if locked_transaction.status != "INITIATED":
            raise MpesaValidationError(
                "This M-PESA transaction has already "
                "been submitted or processed."
            )

        if locked_transaction.checkout_request_id:
            raise MpesaValidationError(
                "An STK request already exists for this transaction."
            )

        locked_transaction.phone_number = phone_number

        # PENDING is used as the submission claim.
        # Even if the application stops during the HTTP request,
        # another request cannot submit the same transaction again.
        locked_transaction.status = "PENDING"

        locked_transaction.failure_reason = (
            "STK request submission is in progress."
        )

        locked_transaction.request_payload = {
            key: value
            for key, value in payload.items()
            if key != "Password"
        }

        locked_transaction.save(
            update_fields=[
                "phone_number",
                "status",
                "failure_reason",
                "request_payload",
                "updated_at",
            ]
        )

    # Do not hold database locks while communicating with Safaricom.
    try:
        response = requests.post(
            request_url,
            json=payload,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=(5, 30),
        )

    except requests.RequestException as exc:
        MpesaTransaction.objects.filter(
            pk=locked_transaction.pk,
            status="PENDING",
        ).update(
            failure_reason=(
                "The STK request outcome is unknown because "
                "communication with Safaricom failed. "
                "Verify the transaction before taking further action."
            ),
            updated_at=timezone.now(),
        )

        raise MpesaAPIError(
            "Unable to confirm whether Safaricom received "
            "the STK request. Do not submit another prompt "
            "until this transaction has been checked."
        ) from exc

    try:
        response_data = response.json()

    except ValueError as exc:
        MpesaTransaction.objects.filter(
            pk=locked_transaction.pk,
            status="PENDING",
        ).update(
            failure_reason=(
                "Safaricom returned an unreadable response. "
                "The transaction outcome is unknown."
            ),
            updated_at=timezone.now(),
        )

        raise MpesaAPIError(
            "Safaricom returned an invalid response. "
            "The transaction requires verification."
        ) from exc

    # Store the response without assuming success.
    if not isinstance(response_data, dict):
        response_data = {}

    if not response.ok:
        reason = (
            response_data.get("errorMessage")
            or response_data.get("ResponseDescription")
            or "Safaricom rejected the STK request."
        )

        MpesaTransaction.objects.filter(
            pk=locked_transaction.pk,
            status="PENDING",
        ).update(
            status="FAILED",
            response_payload=response_data,
            failure_reason=str(reason),
            result_description=str(reason),
            updated_at=timezone.now(),
        )

        raise MpesaAPIError(str(reason))

    response_code = str(
        response_data.get("ResponseCode", "")
    )

    if response_code != "0":
        reason = (
            response_data.get("ResponseDescription")
            or response_data.get("errorMessage")
            or "Safaricom rejected the STK request."
        )

        MpesaTransaction.objects.filter(
            pk=locked_transaction.pk,
            status="PENDING",
        ).update(
            status="FAILED",
            response_payload=response_data,
            failure_reason=str(reason),
            result_code=response_code,
            result_description=str(reason),
            updated_at=timezone.now(),
        )

        raise MpesaAPIError(str(reason))

    checkout_request_id = response_data.get(
        "CheckoutRequestID"
    )

    merchant_request_id = response_data.get(
        "MerchantRequestID"
    )

    if not checkout_request_id or not merchant_request_id:
        MpesaTransaction.objects.filter(
            pk=locked_transaction.pk,
            status="PENDING",
        ).update(
            response_payload=response_data,
            failure_reason=(
                "Safaricom accepted the request but did not "
                "return the expected request identifiers. "
                "Manual verification is required."
            ),
            updated_at=timezone.now(),
        )

        raise MpesaAPIError(
            "Safaricom returned an incomplete response. "
            "The transaction requires verification."
        )

    with transaction.atomic():
        current = (
            MpesaTransaction.objects
            .select_for_update()
            .get(pk=locked_transaction.pk)
        )

        # A callback could theoretically arrive before this
        # response is saved. Never overwrite a completed callback.
        if current.status != "PENDING":
            return {
                "success": current.status == "SUCCESS",
                "message": (
                    "The transaction status was updated "
                    "while the request was being processed."
                ),
                "status": current.status,
                "checkout_request_id": current.checkout_request_id,
            }

        current.merchant_request_id = merchant_request_id
        current.checkout_request_id = checkout_request_id
        current.result_code = response_code
        current.result_description = (
            response_data.get("ResponseDescription", "")
        )
        current.response_payload = response_data
        current.failure_reason = ""

        current.save(
            update_fields=[
                "merchant_request_id",
                "checkout_request_id",
                "result_code",
                "result_description",
                "response_payload",
                "failure_reason",
                "updated_at",
            ]
        )

    return {
        "success": True,
        "message": (
            response_data.get("CustomerMessage")
            or "Payment request sent. Ask the customer to check their phone."
        ),
        "merchant_request_id": merchant_request_id,
        "checkout_request_id": checkout_request_id,
        "status": "PENDING",
    }


# ==========================================================
# CALLBACK HELPERS
# ==========================================================

def _callback_metadata(callback):
    """
    Convert Daraja CallbackMetadata Item entries into a dictionary.
    """

    metadata = (
        callback.get("CallbackMetadata")
        if isinstance(callback, dict)
        else None
    )

    if not isinstance(metadata, dict):
        return {}

    items = metadata.get("Item", [])

    if not isinstance(items, list):
        return {}

    result = {}

    for item in items:
        if not isinstance(item, dict):
            continue

        name = item.get("Name")

        if name:
            result[str(name)] = item.get("Value")

    return result


def _callback_result_code(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _callback_response(message="Accepted"):
    return {
        "ResultCode": 0,
        "ResultDesc": message,
    }


# ==========================================================
# PROCESS SAFARICOM CALLBACK
# ==========================================================

def process_stk_callback(payload):
    """
    Process a Safaricom STK callback.

    Only a validated successful callback creates a Payment.

    Lock order:
        1. Sale
        2. M-PESA transaction

    This matches the sale-first locking convention used by
    the existing sales services.
    """

    if not isinstance(payload, dict):
        raise MpesaValidationError(
            "Invalid callback payload."
        )

    body = payload.get("Body")

    if not isinstance(body, dict):
        raise MpesaValidationError(
            "Callback body is missing."
        )

    callback = body.get("stkCallback")

    if not isinstance(callback, dict):
        raise MpesaValidationError(
            "STK callback information is missing."
        )

    checkout_request_id = str(
        callback.get("CheckoutRequestID") or ""
    ).strip()

    if not checkout_request_id:
        raise MpesaValidationError(
            "Checkout request ID is missing."
        )

    # First lookup is intentionally unlocked.
    # We then lock the sale before locking its transaction.
    transaction_record = (
        MpesaTransaction.objects
        .filter(
            checkout_request_id=checkout_request_id
        )
        .only("id", "sale_id")
        .first()
    )

    if transaction_record is None:
        raise MpesaValidationError(
            "No matching M-PESA transaction was found."
        )

    result_code = _callback_result_code(
        callback.get("ResultCode")
    )

    result_description = str(
        callback.get("ResultDesc") or ""
    )

    metadata = _callback_metadata(callback)

    with transaction.atomic():

        try:
            sale = (
                Sale.objects
                .select_for_update()
                .get(pk=transaction_record.sale_id)
            )
        except Sale.DoesNotExist:
            raise MpesaValidationError(
                "The sale associated with this transaction no longer exists."
            )

        try:
            mpesa_transaction = (
                MpesaTransaction.objects
                .select_for_update()
                .get(
                    pk=transaction_record.pk,
                    checkout_request_id=checkout_request_id,
                )
            )
        except MpesaTransaction.DoesNotExist:
            raise MpesaValidationError(
                "The M-PESA transaction could not be locked."
            )

        # A successful callback may be delivered repeatedly.
        # Return success without creating another payment.
        if mpesa_transaction.status == "SUCCESS":
            return _callback_response(
                "Transaction was already processed."
            )

        # Do not allow a late callback to overwrite a transaction
        # that has already been conclusively rejected/cancelled.
        if mpesa_transaction.status in (
            "FAILED",
            "CANCELLED",
            "TIMEOUT",
        ):
            return _callback_response(
                "Transaction was already closed."
            )

        mpesa_transaction.callback_payload = payload
        mpesa_transaction.callback_received_at = timezone.now()
        mpesa_transaction.result_code = (
            str(result_code)
            if result_code is not None
            else ""
        )
        mpesa_transaction.result_description = (
            result_description
        )

        # Failed, cancelled and timed-out customer prompts.
        if result_code != 0:

            if result_code == 1032:
                mpesa_transaction.status = "CANCELLED"

            elif result_code == 1037:
                mpesa_transaction.status = "TIMEOUT"

            else:
                mpesa_transaction.status = "FAILED"

            mpesa_transaction.failure_reason = (
                result_description
                or "M-PESA payment was not completed."
            )

            mpesa_transaction.save(
                update_fields=[
                    "callback_payload",
                    "callback_received_at",
                    "result_code",
                    "result_description",
                    "status",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return _callback_response(
                "Payment was not completed."
            )

        # Successful callbacks must contain all required metadata.
        callback_amount = metadata.get("Amount")
        callback_phone = metadata.get("PhoneNumber")
        receipt_number = str(
            metadata.get("MpesaReceiptNumber") or ""
        ).strip()

        if (
            callback_amount is None
            or callback_phone is None
            or not receipt_number
        ):
            mpesa_transaction.failure_reason = (
                "Successful callback is missing the amount, "
                "phone number or M-PESA receipt number. "
                "Manual reconciliation is required."
            )

            mpesa_transaction.callback_payload = payload

            mpesa_transaction.save(
                update_fields=[
                    "callback_payload",
                    "callback_received_at",
                    "result_code",
                    "result_description",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return _callback_response(
                "Callback requires manual verification."
            )

        try:
            received_amount = _money(callback_amount)

            received_phone = normalize_phone_number(
                callback_phone
            )

        except (MpesaValidationError, InvalidOperation):
            mpesa_transaction.failure_reason = (
                "Callback amount or phone number is invalid. "
                "Manual reconciliation is required."
            )

            mpesa_transaction.save(
                update_fields=[
                    "callback_payload",
                    "callback_received_at",
                    "result_code",
                    "result_description",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return _callback_response(
                "Callback requires manual verification."
            )

        expected_amount = _money(
            mpesa_transaction.amount
        )

        expected_phone = normalize_phone_number(
            mpesa_transaction.phone_number
        )

        if received_amount != expected_amount:
            mpesa_transaction.failure_reason = (
                "Callback amount does not match the requested "
                "M-PESA amount. Manual reconciliation is required."
            )

            mpesa_transaction.save(
                update_fields=[
                    "callback_payload",
                    "callback_received_at",
                    "result_code",
                    "result_description",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return _callback_response(
                "Payment amount mismatch."
            )

        if received_phone != expected_phone:
            mpesa_transaction.failure_reason = (
                "Callback phone number does not match the "
                "requested customer number. "
                "Manual reconciliation is required."
            )

            mpesa_transaction.save(
                update_fields=[
                    "callback_payload",
                    "callback_received_at",
                    "result_code",
                    "result_description",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return _callback_response(
                "Payment phone number mismatch."
            )

        # Prevent a receipt from being assigned to another transaction.
        duplicate_receipt = (
            MpesaTransaction.objects
            .filter(receipt_number=receipt_number)
            .exclude(pk=mpesa_transaction.pk)
            .exists()
        )

        if duplicate_receipt:
            mpesa_transaction.failure_reason = (
                "This M-PESA receipt number is already linked "
                "to another transaction."
            )

            mpesa_transaction.save(
                update_fields=[
                    "callback_payload",
                    "callback_received_at",
                    "result_code",
                    "result_description",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return _callback_response(
                "Duplicate receipt requires reconciliation."
            )

        # Safaricom has confirmed that money was received.
        # Record that external success even if the sale can no
        # longer safely accept the payment.
        mpesa_transaction.status = "SUCCESS"
        mpesa_transaction.receipt_number = receipt_number
        mpesa_transaction.completed_at = timezone.now()
        mpesa_transaction.failure_reason = ""

        if sale.status != "OPEN":
            mpesa_transaction.failure_reason = (
                "Safaricom confirmed payment, but the sale is "
                "no longer open. No sales payment was created. "
                "Manual reconciliation or refund is required."
            )

            mpesa_transaction.save(
                update_fields=[
                    "callback_payload",
                    "callback_received_at",
                    "result_code",
                    "result_description",
                    "status",
                    "receipt_number",
                    "completed_at",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return _callback_response(
                "Payment received; sale requires reconciliation."
            )

        total_paid = sale.payments.aggregate(
            total=Sum("amount")
        )["total"] or ZERO_MONEY

        outstanding = _money(
            sale.total_amount - total_paid
        )

        if outstanding <= ZERO_MONEY:
            mpesa_transaction.failure_reason = (
                "Safaricom confirmed payment, but the sale "
                "has no outstanding balance. No payment was "
                "created. Manual reconciliation is required."
            )

            mpesa_transaction.save(
                update_fields=[
                    "callback_payload",
                    "callback_received_at",
                    "result_code",
                    "result_description",
                    "status",
                    "receipt_number",
                    "completed_at",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return _callback_response(
                "Payment received; sale requires reconciliation."
            )

        if received_amount > outstanding:
            mpesa_transaction.failure_reason = (
                "Safaricom confirmed payment, but the amount "
                "exceeds the current sale balance. No payment "
                "was created. Manual reconciliation or refund "
                "is required."
            )

            mpesa_transaction.save(
                update_fields=[
                    "callback_payload",
                    "callback_received_at",
                    "result_code",
                    "result_description",
                    "status",
                    "receipt_number",
                    "completed_at",
                    "failure_reason",
                    "updated_at",
                ]
            )

            return _callback_response(
                "Payment received; amount requires reconciliation."
            )

        # Create exactly one sales payment.
        payment = Payment.objects.create(
            sale=sale,
            method="MPESA",
            amount=received_amount,
            amount_received=received_amount,
            change_due=ZERO_MONEY,
            reference=receipt_number,
        )

        mpesa_transaction.payment = payment

        mpesa_transaction.save(
            update_fields=[
                "callback_payload",
                "callback_received_at",
                "result_code",
                "result_description",
                "status",
                "receipt_number",
                "completed_at",
                "payment",
                "failure_reason",
                "updated_at",
            ]
        )

        # Calculate the balance after this payment.
        new_total_paid = _money(
            total_paid + received_amount
        )

        if new_total_paid == _money(sale.total_amount):
            try:
                # Uses the existing stock deduction and
                # sale completion workflow.
                complete_sale(sale_id=sale.pk)

            except ValidationError as exc:
                # The payment remains recorded because Safaricom
                # has already confirmed receipt of the money.
                # The sale stays OPEN for staff reconciliation.
                mpesa_transaction.failure_reason = (
                    "M-PESA payment was received and recorded, "
                    "but the sale could not be completed: "
                    + " ".join(exc.messages)
                )

                mpesa_transaction.save(
                    update_fields=[
                        "failure_reason",
                        "updated_at",
                    ]
                )

    return _callback_response(
        "M-PESA payment processed successfully."
    )