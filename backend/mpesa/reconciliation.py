
import logging

import requests

from django.db import transaction
from django.utils import timezone

from .authentication import (
    MpesaAuthenticationError,
    MpesaConfigurationError,
    get_access_token,
    get_mpesa_configuration,
)

from .models import MpesaTransaction

from .services import (
    MpesaAPIError,
    MpesaValidationError,
    generate_password,
)


logger = logging.getLogger(__name__)

MIN_QUERY_INTERVAL_SECONDS = 10


def query_stk_status(transaction_id):
    """
    Query Safaricom for the status of an existing STK Push.

    SAFETY RULES:

    1. Only PENDING transactions can be queried.
    2. A transaction must have a CheckoutRequestID.
    3. Queries are rate-limited.
    4. Query responses are stored separately.
    5. Query results never create sales.Payment records.
    6. Query results never independently change the
       transaction's final database status.
    7. The original callback remains responsible for
       normal payment recording.
    """

    # First check the local transaction.
    try:
        record = MpesaTransaction.objects.get(
            pk=transaction_id
        )

    except MpesaTransaction.DoesNotExist:
        raise MpesaValidationError(
            "M-PESA transaction was not found."
        )

    # A transaction already confirmed by the callback
    # does not need another Safaricom query.
    if record.status == "SUCCESS":
        return {
            "success": True,
            "database_status": "SUCCESS",
            "query_status": "ALREADY_CONFIRMED",
            "message": (
                "This payment has already been confirmed "
                "and recorded."
            ),
            "receipt_number": record.receipt_number,
            "checkout_request_id": record.checkout_request_id,
        }

    if record.status != "PENDING":
        raise MpesaValidationError(
            "Only pending M-PESA transactions can be queried."
        )

    if not record.checkout_request_id:
        raise MpesaValidationError(
            "This transaction does not have a Safaricom "
            "CheckoutRequestID. It cannot be queried yet."
        )

    # Validate the Daraja configuration.
    config = get_mpesa_configuration()

    access_token = get_access_token()

    # Atomically claim this query attempt.
    with transaction.atomic():

        try:
            locked_record = (
                MpesaTransaction.objects
                .select_for_update()
                .get(pk=transaction_id)
            )

        except MpesaTransaction.DoesNotExist:
            raise MpesaValidationError(
                "M-PESA transaction was not found."
            )

        # Recheck after obtaining the lock.
        # A callback may have arrived since the initial lookup.
        if locked_record.status == "SUCCESS":
            return {
                "success": True,
                "database_status": "SUCCESS",
                "query_status": "ALREADY_CONFIRMED",
                "message": (
                    "This payment has already been confirmed "
                    "and recorded."
                ),
                "receipt_number": locked_record.receipt_number,
                "checkout_request_id": (
                    locked_record.checkout_request_id
                ),
            }

        if locked_record.status != "PENDING":
            raise MpesaValidationError(
                "This transaction is no longer pending."
            )

        if not locked_record.checkout_request_id:
            raise MpesaValidationError(
                "CheckoutRequestID is missing."
            )

        now = timezone.now()

        if locked_record.last_queried_at:
            elapsed = (
                now - locked_record.last_queried_at
            ).total_seconds()

            if elapsed < MIN_QUERY_INTERVAL_SECONDS:
                remaining = max(
                    1,
                    int(
                        MIN_QUERY_INTERVAL_SECONDS - elapsed
                    ),
                )

                raise MpesaValidationError(
                    f"Please wait at least {remaining} seconds "
                    "before querying this transaction again."
                )

        # Record the query attempt before sending the request.
        locked_record.last_queried_at = now

        locked_record.save(
            update_fields=[
                "last_queried_at",
                "updated_at",
            ]
        )

        checkout_request_id = (
            locked_record.checkout_request_id
        )

    # Build the Safaricom STK Query request.
    timestamp = timezone.localtime().strftime(
        "%Y%m%d%H%M%S"
    )

    shortcode = config["shortcode"]

    password = generate_password(
        shortcode,
        config["passkey"],
        timestamp,
    )

    payload = {
        "BusinessShortCode": shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "CheckoutRequestID": checkout_request_id,
    }

    request_url = (
        f"{config['base_url']}"
        "/mpesa/stkpushquery/v1/query"
    )

    # Communicate with Safaricom without holding database locks.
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
        logger.warning(
            "M-PESA STK Query communication failed "
            "for transaction %s.",
            transaction_id,
        )

        raise MpesaAPIError(
            "Unable to communicate with Safaricom. "
            "The local payment status remains unchanged. "
            "Try again later."
        ) from exc

    try:
        response_data = response.json()

    except ValueError as exc:
        raise MpesaAPIError(
            "Safaricom returned an unreadable STK Query response. "
            "The local payment status remains unchanged."
        ) from exc

    if not isinstance(response_data, dict):
        raise MpesaAPIError(
            "Safaricom returned an invalid STK Query response."
        )

    # Save the query response separately.
    # Do not overwrite response_payload or callback_payload.
    MpesaTransaction.objects.filter(
        pk=transaction_id,
    ).update(
        query_payload=response_data,
        updated_at=timezone.now(),
    )

    if not response.ok:
        reason = (
            response_data.get("errorMessage")
            or response_data.get("ResponseDescription")
            or "Safaricom could not complete the status query."
        )

        raise MpesaAPIError(str(reason))

    response_code = str(
        response_data.get("ResponseCode", "")
    )

    if response_code != "0":
        reason = (
            response_data.get("errorMessage")
            or response_data.get("ResponseDescription")
            or "Safaricom rejected the status query."
        )

        raise MpesaAPIError(str(reason))

    result_code = response_data.get("ResultCode")

    if result_code is None:
        query_status = "UNKNOWN"

        message = (
            "Safaricom did not provide a final transaction result. "
            "The transaction remains pending."
        )

    else:
        result_code = str(result_code)

        if result_code == "0":
            query_status = "SUCCESS_REPORTED"

            message = (
                "Safaricom reports a successful STK transaction. "
                "The local transaction remains pending until "
                "the payment is verified and its receipt details "
                "are safely reconciled."
            )

        elif result_code == "4999":
            query_status = "PROCESSING"

            message = (
                "Safaricom reports that the transaction is still "
                "being processed. Check again later."
            )

        elif result_code == "1032":
            query_status = "CANCELLED_REPORTED"

            message = (
                "Safaricom reports that the customer cancelled "
                "the payment request. The local transaction "
                "has not been automatically closed."
            )

        elif result_code == "1037":
            query_status = "TIMEOUT_REPORTED"

            message = (
                "Safaricom reports a transaction timeout. "
                "The local transaction has not been "
                "automatically closed."
            )

        else:
            query_status = "FAILURE_REPORTED"

            message = (
                response_data.get("ResultDesc")
                or "Safaricom reports that the payment "
                   "was not completed."
            )

    # Read the latest database state because a callback could
    # have arrived while the query was running.
    current = MpesaTransaction.objects.get(
        pk=transaction_id
    )

    return {
        "success": True,
        "database_status": current.status,
        "query_status": query_status,
        "result_code": (
            str(result_code)
            if result_code is not None
            else None
        ),
        "result_description": response_data.get(
            "ResultDesc",
            "",
        ),
        "message": message,
        "receipt_number": current.receipt_number,
        "checkout_request_id": current.checkout_request_id,
    }
