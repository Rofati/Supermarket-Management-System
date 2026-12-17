
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import path, reverse
from django.utils.html import format_html
from django.template.response import TemplateResponse

from .models import Purchase, PurchaseItem
from .services import receive_purchase


class PurchaseItemInline(admin.TabularInline):
    model = PurchaseItem
    extra = 1


@admin.register(Purchase)
class PurchaseAdmin(admin.ModelAdmin):
    list_display = (
        "reference",
        "supplier",
        "purchase_date",
        "status",
        "payment_status",
        "receive_button",
    )

    search_fields = ("reference", "supplier__name")
    list_filter = ("status", "payment_status", "purchase_date")
    inlines = [PurchaseItemInline]

    def get_urls(self):
        urls = super().get_urls()

        custom_urls = [
            path(
                "<int:purchase_id>/receive/",
                self.admin_site.admin_view(self.receive_view),
                name="purchasing_purchase_receive",
            ),
        ]

        return custom_urls + urls

    @admin.display(description="Action")
    def receive_button(self, obj):
        if obj.status != "DRAFT":
            return "Already processed"

        url = reverse(
            "admin:purchasing_purchase_receive",
            args=[obj.pk],
        )

        return format_html(
            '<a class="button" href="{}">Review receipt</a>',
            url,
        )

    def receive_view(self, request, purchase_id):
        purchase = self.get_object(request, purchase_id)

        if purchase is None:
            self.message_user(
                request,
                "Purchase not found.",
                messages.ERROR,
            )
            return redirect("admin:purchasing_purchase_changelist")

        if request.method == "POST":
            try:
                receive_purchase(purchase_id)
                self.message_user(
                    request,
                    "Purchase received. Stock updated successfully.",
                    messages.SUCCESS,
                )
            except (ValidationError, Purchase.DoesNotExist) as error:
                self.message_user(
                    request,
                    str(error),
                    messages.ERROR,
                )

            return redirect("admin:purchasing_purchase_changelist")

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": "Confirm purchase receipt",
            "purchase": purchase,
            "items": purchase.items.select_related("product"),
        }

        return TemplateResponse(
            request,
            "admin/purchasing/confirm_receive.html",
            context,
        )


@admin.register(PurchaseItem)
class PurchaseItemAdmin(admin.ModelAdmin):
    list_display = (
        "purchase",
        "product",
        "quantity",
        "unit_cost",
    )
    search_fields = ("purchase__reference", "product__name")
