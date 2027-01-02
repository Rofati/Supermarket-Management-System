from django.contrib import admin

from .models import MpesaTransaction


@admin.register(MpesaTransaction)
class MpesaTransactionAdmin(admin.ModelAdmin):

    list_display = (
        "sale",
        "phone_number",
        "amount",
        "status",
        "receipt_number",
        "created_at",
    )

    list_filter = (
        "status",
        "created_at",
    )

    search_fields = (
        "sale__reference",
        "phone_number",
        "receipt_number",
        "checkout_request_id",
        "merchant_request_id",
    )

    readonly_fields = (
        "sale",
        "phone_number",
        "amount",
        "status",
        "merchant_request_id",
        "checkout_request_id",
        "receipt_number",
        "result_code",
        "result_description",
        "failure_reason",
        "payment",
        "request_payload",
        "response_payload",
        "callback_payload",
        "callback_received_at",
        "completed_at",
        "created_at",
        "updated_at",
    )

    date_hierarchy = "created_at"

    ordering = ("-created_at",)

    list_per_page = 30