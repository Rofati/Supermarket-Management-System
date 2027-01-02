
from decimal import Decimal

from django.db import models
from django.core.validators import MinValueValidator


class MpesaTransaction(models.Model):

    STATUS_CHOICES = [
        ("INITIATED", "Initiated"),
        ("PENDING", "Pending"),
        ("SUCCESS", "Successful"),
        ("FAILED", "Failed"),
        ("CANCELLED", "Cancelled"),
        ("TIMEOUT", "Timed Out"),
    ]

    # Link to the original supermarket sale.
    sale = models.ForeignKey(
        "sales.Sale",
        on_delete=models.PROTECT,
        related_name="mpesa_transactions",
    )

    # Customer's Safaricom number.
    phone_number = models.CharField(
        max_length=15,
    )

    # Amount requested through STK Push.
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01")),
        ],
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="INITIATED",
        db_index=True,
    )

    # Safaricom transaction identifiers.
    merchant_request_id = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        db_index=True,
    )

    checkout_request_id = models.CharField(
        max_length=100,
        blank=True,
        null=True,
        unique=True,
    )

    # M-PESA receipt number returned after successful payment.
    receipt_number = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        unique=True,
    )

    # Safaricom response information.
    result_code = models.CharField(
        max_length=20,
        blank=True,
    )

    result_description = models.TextField(
        blank=True,
    )

    failure_reason = models.TextField(
        blank=True,
    )

    # Link to the actual Payment record created after confirmation.
    payment = models.OneToOneField(
        "sales.Payment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mpesa_transaction",
    )

    # Original STK Push request and response.
    request_payload = models.JSONField(
        default=dict,
        blank=True,
    )

    response_payload = models.JSONField(
        default=dict,
        blank=True,
    )

    # Original Safaricom callback.
    callback_payload = models.JSONField(
        default=dict,
        blank=True,
    )

    # Latest STK Query response.
    # Kept separate from the original STK Push response
    # and callback payload.
    query_payload = models.JSONField(
        default=dict,
        blank=True,
    )

    # Time of the most recent STK Query attempt.
    last_queried_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    # Transaction timestamps.
    callback_received_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    completed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "M-PESA Transaction"
        verbose_name_plural = "M-PESA Transactions"

        indexes = [
            models.Index(
                fields=["sale", "status"],
                name="mpesa_sale_status_idx",
            ),
            models.Index(
                fields=["phone_number", "created_at"],
                name="mpesa_phone_date_idx",
            ),
        ]

    def __str__(self):
        return (
            f"{self.sale.reference} - "
            f"{self.phone_number} - "
            f"{self.status}"
        )
