
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from employees.models import Employee
from inventory.models import Category, Product
from sales.models import Payment, Sale, SaleItem

from .authentication import MpesaConfigurationError
from .models import MpesaTransaction
from .services import (
    MpesaAPIError,
    MpesaServiceError,
    MpesaValidationError,
    normalize_phone_number,
    process_stk_callback,
    validate_stk_amount,
)


User = get_user_model()

TEST_CALLBACK_SECRET = "test-callback-secret-for-unit-tests-123456"


# ==========================================================
# VALIDATION TESTS
# ==========================================================

class MpesaValidationTests(APITestCase):

    def test_normalize_kenyan_mobile_numbers(self):
        self.assertEqual(
            normalize_phone_number("0712345678"),
            "254712345678",
        )

        self.assertEqual(
            normalize_phone_number("0112345678"),
            "254112345678",
        )

        self.assertEqual(
            normalize_phone_number("+254712345678"),
            "254712345678",
        )

        self.assertEqual(
            normalize_phone_number("254712345678"),
            "254712345678",
        )

    def test_invalid_phone_numbers_are_rejected(self):
        invalid_numbers = [
            "",
            "071234",
            "1234567890",
            "254812345678",
            "abcdefghij",
            "07123456789",
        ]

        for phone in invalid_numbers:
            with self.subTest(phone=phone):
                with self.assertRaises(MpesaValidationError):
                    normalize_phone_number(phone)

    def test_valid_whole_ksh_amount(self):
        self.assertEqual(
            validate_stk_amount("1500"),
            1500,
        )

        self.assertEqual(
            validate_stk_amount(Decimal("250")),
            250,
        )

    def test_amount_with_cents_is_rejected(self):
        with self.assertRaises(MpesaValidationError):
            validate_stk_amount("1500.50")

    def test_zero_and_negative_amounts_are_rejected(self):
        for amount in ("0", "-1", "-100"):
            with self.subTest(amount=amount):
                with self.assertRaises(MpesaValidationError):
                    validate_stk_amount(amount)


# ==========================================================
# SHARED TEST FIXTURES
# ==========================================================

class MpesaTestDataMixin:

    def setUp(self):
        super().setUp()

        self.cashier = self.create_employee_user(
            username="cashier1",
            employee_number="EMP-MPESA-001",
            role="CASHIER",
        )

        self.manager = self.create_employee_user(
            username="manager1",
            employee_number="EMP-MPESA-002",
            role="MANAGER",
        )

        self.category = Category.objects.create(
            name="M-PESA Test Category",
        )

        self.product = Product.objects.create(
            name="M-PESA Test Product",
            barcode="MPESA-TEST-001",
            category=self.category,
            purchase_price=Decimal("50.00"),
            selling_price=Decimal("100.00"),
            tax_category="ZERO_RATED",
            tax_rate=Decimal("0.00"),
            price_includes_tax=True,
            current_stock=10,
            reorder_level=2,
            unit="pcs",
        )

        self.sale = self.create_sale(
            cashier=self.cashier,
            reference="SALE-MPESA-001",
        )

    def create_employee_user(
        self,
        username,
        employee_number,
        role="CASHIER",
        employment_status="ACTIVE",
    ):
        user = User.objects.create_user(
            username=username,
            password="TestPassword123!",
        )

        Employee.objects.create(
            employee_number=employee_number,
            first_name=username,
            last_name="Test",
            role=role,
            user=user,
            employment_status=employment_status,
            date_hired=date.today(),
        )

        return user

    def create_sale(
        self,
        cashier=None,
        reference="SALE-MPESA-TEST",
        total=Decimal("100.00"),
        status_value="OPEN",
    ):
        sale = Sale.objects.create(
            reference=reference,
            cashier=cashier or self.cashier,
            subtotal=total,
            discount=Decimal("0.00"),
            total_amount=total,
            taxable_amount=Decimal("0.00"),
            vat_amount=Decimal("0.00"),
            zero_rated_amount=total,
            exempt_amount=Decimal("0.00"),
            status=status_value,
        )

        SaleItem.objects.create(
            sale=sale,
            product=self.product,
            product_name=self.product.name,
            barcode=self.product.barcode,
            quantity=Decimal("1.00"),
            unit_price=total,
            line_total=total,
            tax_category="ZERO_RATED",
            tax_rate=Decimal("0.00"),
            taxable_amount=Decimal("0.00"),
            vat_amount=Decimal("0.00"),
            zero_rated_amount=total,
            exempt_amount=Decimal("0.00"),
        )

        return sale

    def create_mpesa_transaction(
        self,
        sale=None,
        phone_number="254712345678",
        amount=Decimal("100.00"),
        transaction_status="PENDING",
        checkout_request_id=None,
        receipt_number=None,
    ):
        return MpesaTransaction.objects.create(
            sale=sale or self.sale,
            phone_number=phone_number,
            amount=amount,
            status=transaction_status,
            checkout_request_id=checkout_request_id,
            receipt_number=receipt_number,
        )

    def successful_stk_mock(self, transaction_record):
        """
        Simulates a successful Daraja STK Push submission.

        This does not simulate a successful customer payment.
        The actual payment must still be confirmed by callback.
        """

        transaction_record.status = "PENDING"
        transaction_record.checkout_request_id = (
            "ws_CO_TEST_CHECKOUT_001"
        )
        transaction_record.merchant_request_id = (
            "TEST_MERCHANT_REQUEST_001"
        )

        transaction_record.save(
            update_fields=[
                "status",
                "checkout_request_id",
                "merchant_request_id",
                "updated_at",
            ]
        )

        return {
            "message": "STK Push request accepted.",
        }


# ==========================================================
# CALLBACK SERVICE TESTS
# ==========================================================

class MpesaCallbackTests(MpesaTestDataMixin, APITestCase):

    def build_callback(
        self,
        checkout_request_id,
        result_code=0,
        amount=100,
        phone_number="254712345678",
        receipt_number="TESTRECEIPT001",
        include_metadata=True,
    ):
        metadata = []

        if include_metadata:
            metadata = [
                {
                    "Name": "Amount",
                    "Value": amount,
                },
                {
                    "Name": "MpesaReceiptNumber",
                    "Value": receipt_number,
                },
                {
                    "Name": "PhoneNumber",
                    "Value": int(phone_number),
                },
            ]

        return {
            "Body": {
                "stkCallback": {
                    "MerchantRequestID": "TEST_MERCHANT_REQUEST",
                    "CheckoutRequestID": checkout_request_id,
                    "ResultCode": result_code,
                    "ResultDesc": (
                        "The service request is processed successfully."
                        if result_code == 0
                        else "The request was not successful."
                    ),
                    "CallbackMetadata": {
                        "Item": metadata,
                    },
                },
            },
        }

    def send_callback(self, payload):
        return process_stk_callback(payload)

    def test_successful_payment_creates_one_payment(self):
        transaction_record = self.create_mpesa_transaction(
            checkout_request_id="CHECKOUT_SUCCESS_001",
        )

        payload = self.build_callback(
            "CHECKOUT_SUCCESS_001",
            receipt_number="RECEIPT_SUCCESS_001",
        )

        self.send_callback(payload)

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "SUCCESS",
        )

        self.assertIsNotNone(
            transaction_record.payment_id
        )

        self.assertEqual(
            Payment.objects.filter(
                sale=self.sale,
                method="MPESA",
            ).count(),
            1,
        )

    def test_duplicate_successful_callback_does_not_duplicate_payment(self):
        transaction_record = self.create_mpesa_transaction(
            checkout_request_id="CHECKOUT_DUPLICATE_001",
        )

        payload = self.build_callback(
            "CHECKOUT_DUPLICATE_001",
            receipt_number="RECEIPT_DUPLICATE_001",
        )

        self.send_callback(payload)
        self.send_callback(payload)

        self.assertEqual(
            Payment.objects.filter(
                sale=self.sale,
                method="MPESA",
            ).count(),
            1,
        )

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "SUCCESS",
        )

    def test_cancelled_payment_does_not_create_payment(self):
        transaction_record = self.create_mpesa_transaction(
            checkout_request_id="CHECKOUT_CANCELLED_001",
        )

        payload = self.build_callback(
            "CHECKOUT_CANCELLED_001",
            result_code=1032,
        )

        self.send_callback(payload)

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "CANCELLED",
        )

        self.assertEqual(
            Payment.objects.filter(sale=self.sale).count(),
            0,
        )

    def test_timeout_does_not_create_payment(self):
        transaction_record = self.create_mpesa_transaction(
            checkout_request_id="CHECKOUT_TIMEOUT_001",
        )

        payload = self.build_callback(
            "CHECKOUT_TIMEOUT_001",
            result_code=1037,
        )

        self.send_callback(payload)

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "TIMEOUT",
        )

        self.assertEqual(
            Payment.objects.filter(sale=self.sale).count(),
            0,
        )

    def test_failed_payment_does_not_create_payment(self):
        transaction_record = self.create_mpesa_transaction(
            checkout_request_id="CHECKOUT_FAILED_001",
        )

        payload = self.build_callback(
            "CHECKOUT_FAILED_001",
            result_code=1,
        )

        self.send_callback(payload)

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "FAILED",
        )

        self.assertEqual(
            Payment.objects.filter(sale=self.sale).count(),
            0,
        )

    def test_amount_mismatch_does_not_create_payment(self):
        transaction_record = self.create_mpesa_transaction(
            checkout_request_id="CHECKOUT_AMOUNT_MISMATCH",
        )

        payload = self.build_callback(
            "CHECKOUT_AMOUNT_MISMATCH",
            amount=50,
        )

        self.send_callback(payload)

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "PENDING",
        )

        self.assertIsNotNone(
            transaction_record.failure_reason
        )

        self.assertEqual(
            Payment.objects.filter(sale=self.sale).count(),
            0,
        )

    def test_phone_mismatch_does_not_create_payment(self):
        transaction_record = self.create_mpesa_transaction(
            checkout_request_id="CHECKOUT_PHONE_MISMATCH",
        )

        payload = self.build_callback(
            "CHECKOUT_PHONE_MISMATCH",
            phone_number="254722222222",
        )

        self.send_callback(payload)

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "PENDING",
        )

        self.assertIsNotNone(
            transaction_record.failure_reason
        )

        self.assertEqual(
            Payment.objects.filter(sale=self.sale).count(),
            0,
        )

    def test_missing_callback_metadata_does_not_create_payment(self):
        transaction_record = self.create_mpesa_transaction(
            checkout_request_id="CHECKOUT_MISSING_METADATA",
        )

        payload = self.build_callback(
            "CHECKOUT_MISSING_METADATA",
            include_metadata=False,
        )

        self.send_callback(payload)

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "PENDING",
        )

        self.assertIsNotNone(
            transaction_record.failure_reason
        )

        self.assertEqual(
            Payment.objects.filter(sale=self.sale).count(),
            0,
        )

    def test_partial_payment_keeps_sale_open(self):
        transaction_record = self.create_mpesa_transaction(
            amount=Decimal("40.00"),
            checkout_request_id="CHECKOUT_PARTIAL_001",
        )

        payload = self.build_callback(
            "CHECKOUT_PARTIAL_001",
            amount=40,
            receipt_number="RECEIPT_PARTIAL_001",
        )

        self.send_callback(payload)

        self.sale.refresh_from_db()

        self.assertEqual(
            self.sale.status,
            "OPEN",
        )

        self.assertEqual(
            self.sale.payments.aggregate(
                total=__import__(
                    "django.db.models",
                    fromlist=["Sum"],
                ).Sum("amount")
            )["total"],
            Decimal("40.00"),
        )

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "SUCCESS",
        )

    def test_final_payment_completes_sale_and_deducts_stock(self):
        Payment.objects.create(
            sale=self.sale,
            method="CASH",
            amount=Decimal("40.00"),
            amount_received=Decimal("40.00"),
            change_due=Decimal("0.00"),
            reference="CASH-PARTIAL-001",
        )

        transaction_record = self.create_mpesa_transaction(
            amount=Decimal("60.00"),
            checkout_request_id="CHECKOUT_FINAL_001",
        )

        payload = self.build_callback(
            "CHECKOUT_FINAL_001",
            amount=60,
            receipt_number="RECEIPT_FINAL_001",
        )

        self.send_callback(payload)

        self.sale.refresh_from_db()
        self.product.refresh_from_db()

        self.assertEqual(
            self.sale.status,
            "COMPLETED",
        )

        self.assertEqual(
            self.product.current_stock,
            Decimal("9.00"),
        )

        transaction_record.refresh_from_db()

        self.assertEqual(
            transaction_record.status,
            "SUCCESS",
        )

        self.assertIsNotNone(
            transaction_record.payment_id
        )

    def test_unknown_checkout_request_is_rejected(self):
        payload = self.build_callback(
            "UNKNOWN_CHECKOUT_REQUEST",
        )

        with self.assertRaises(MpesaServiceError):
            self.send_callback(payload)

    def test_duplicate_receipt_cannot_be_used_for_another_transaction(self):
        first_transaction = self.create_mpesa_transaction(
            amount=Decimal("40.00"),
            checkout_request_id="CHECKOUT_RECEIPT_FIRST",
        )

        first_payload = self.build_callback(
            "CHECKOUT_RECEIPT_FIRST",
            amount=40,
            receipt_number="DUPLICATE_RECEIPT_001",
        )

        self.send_callback(first_payload)

        second_transaction = self.create_mpesa_transaction(
            amount=Decimal("60.00"),
            checkout_request_id="CHECKOUT_RECEIPT_SECOND",
        )

        second_payload = self.build_callback(
            "CHECKOUT_RECEIPT_SECOND",
            amount=60,
            receipt_number="DUPLICATE_RECEIPT_001",
        )

        self.send_callback(second_payload)

        first_transaction.refresh_from_db()
        second_transaction.refresh_from_db()

        self.assertEqual(
            first_transaction.status,
            "SUCCESS",
        )

        self.assertEqual(
            second_transaction.status,
            "PENDING",
        )

        self.assertEqual(
            Payment.objects.filter(
                sale=self.sale,
                method="MPESA",
            ).count(),
            1,
        )


# ==========================================================
# STK PUSH API ENDPOINT TESTS
# ==========================================================

class MpesaSTKPushAPITests(MpesaTestDataMixin, APITestCase):

    def setUp(self):
        super().setUp()

        self.url = reverse(
            "mpesa:stk_push",
            kwargs={"sale_id": self.sale.id},
        )

        self.valid_payload = {
            "phone_number": "0712345678",
        }

        self.client.force_authenticate(
            user=self.cashier,
        )

    @patch("mpesa.views.initiate_stk_push")
    def test_cashier_can_initiate_stk_push(self, mock_initiate):
        mock_initiate.side_effect = self.successful_stk_mock

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(
            response.data["success"]
        )

        self.assertEqual(
            response.data["amount"],
            "100.00",
        )

        self.assertEqual(
            response.data["phone_number"],
            "254712345678",
        )

        self.assertEqual(
            MpesaTransaction.objects.filter(
                sale=self.sale,
            ).count(),
            1,
        )

        mock_initiate.assert_called_once()

    def test_unauthenticated_request_is_rejected(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            0,
        )

    def test_user_without_employee_profile_is_rejected(self):
        user = User.objects.create_user(
            username="no_employee",
            password="TestPassword123!",
        )

        self.client.force_authenticate(user=user)

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            0,
        )

    def test_inactive_employee_is_rejected(self):
        inactive_user = self.create_employee_user(
            username="inactive_cashier",
            employee_number="EMP-MPESA-INACTIVE",
            role="CASHIER",
            employment_status="INACTIVE",
        )

        self.client.force_authenticate(
            user=inactive_user,
        )

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            0,
        )

    def test_cashier_cannot_access_another_cashiers_sale(self):
        another_sale = self.create_sale(
            cashier=self.manager,
            reference="SALE-OTHER-CASHIER-001",
        )

        url = reverse(
            "mpesa:stk_push",
            kwargs={"sale_id": another_sale.id},
        )

        response = self.client.post(
            url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            0,
        )

    @patch("mpesa.views.initiate_stk_push")
    def test_manager_can_access_another_cashiers_sale(
        self,
        mock_initiate,
    ):
        another_sale = self.create_sale(
            cashier=self.manager,
            reference="SALE-MANAGER-ACCESS-001",
        )

        url = reverse(
            "mpesa:stk_push",
            kwargs={"sale_id": another_sale.id},
        )

        self.client.force_authenticate(
            user=self.manager,
        )

        mock_initiate.side_effect = self.successful_stk_mock

        response = self.client.post(
            url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["sale_id"],
            another_sale.id,
        )

        mock_initiate.assert_called_once()

    @patch("mpesa.views.initiate_stk_push")
    def test_superuser_can_initiate_stk_push(
        self,
        mock_initiate,
    ):
        admin = User.objects.create_superuser(
            username="mpesa_admin",
            email="admin@example.com",
            password="TestPassword123!",
        )

        self.client.force_authenticate(
            user=admin,
        )

        mock_initiate.side_effect = self.successful_stk_mock

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        mock_initiate.assert_called_once()

    def test_invalid_phone_number_is_rejected(self):
        response = self.client.post(
            self.url,
            {"phone_number": "12345"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            0,
        )

    def test_missing_sale_returns_404(self):
        url = reverse(
            "mpesa:stk_push",
            kwargs={"sale_id": 999999},
        )

        response = self.client.post(
            url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            0,
        )

    def test_completed_sale_is_rejected(self):
        self.sale.status = "COMPLETED"
        self.sale.save(update_fields=["status"])

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            0,
        )

    def test_fully_paid_sale_is_rejected(self):
        Payment.objects.create(
            sale=self.sale,
            method="CASH",
            amount=Decimal("100.00"),
            amount_received=Decimal("100.00"),
            change_due=Decimal("0.00"),
            reference="FULL-CASH-PAYMENT-001",
        )

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            0,
        )

    @patch("mpesa.views.initiate_stk_push")
    def test_stk_amount_uses_outstanding_balance_after_partial_payment(
        self,
        mock_initiate,
    ):
        Payment.objects.create(
            sale=self.sale,
            method="CASH",
            amount=Decimal("40.00"),
            amount_received=Decimal("40.00"),
            change_due=Decimal("0.00"),
            reference="PARTIAL-CASH-PAYMENT-001",
        )

        mock_initiate.side_effect = self.successful_stk_mock

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        transaction_record = MpesaTransaction.objects.get(
            sale=self.sale,
        )

        self.assertEqual(
            transaction_record.amount,
            Decimal("60.00"),
        )

        mock_initiate.assert_called_once()

    def test_duplicate_active_request_returns_409(self):
        existing = self.create_mpesa_transaction(
            transaction_status="PENDING",
            checkout_request_id="EXISTING_CHECKOUT_001",
        )

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_409_CONFLICT,
        )

        self.assertEqual(
            response.data["transaction_id"],
            existing.id,
        )

        self.assertEqual(
            MpesaTransaction.objects.filter(
                sale=self.sale,
            ).count(),
            1,
        )

    @patch("mpesa.views.initiate_stk_push")
    def test_service_error_returns_502(
        self,
        mock_initiate,
    ):
        mock_initiate.side_effect = MpesaAPIError(
            "Safaricom API request failed."
        )

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_502_BAD_GATEWAY,
        )

        self.assertFalse(
            response.data["success"]
        )

        self.assertIn(
            "transaction_id",
            response.data,
        )

        self.assertIn(
            "transaction_status",
            response.data,
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            1,
        )

    @patch("mpesa.views.initiate_stk_push")
    def test_unexpected_service_error_returns_500(
        self,
        mock_initiate,
    ):
        mock_initiate.side_effect = RuntimeError(
            "Unexpected test error."
        )

        response = self.client.post(
            self.url,
            self.valid_payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

        self.assertFalse(
            response.data["success"]
        )

        self.assertTrue(
            response.data["requires_verification"]
        )

        self.assertEqual(
            MpesaTransaction.objects.count(),
            1,
        )


# ==========================================================
# PUBLIC CALLBACK API ENDPOINT TESTS
# ==========================================================

class MpesaCallbackAPITests(MpesaTestDataMixin, APITestCase):

    def setUp(self):
        super().setUp()

        self.callback_secret = TEST_CALLBACK_SECRET

        self.url = reverse(
            "mpesa:stk_callback",
            kwargs={
                "callback_secret": self.callback_secret,
            },
        )

        # Callback must work without desktop authentication.
        self.client.force_authenticate(user=None)

        # Supply a test secret without requiring real M-PESA
        # credentials or environment configuration.
        self.callback_secret_patcher = patch(
            "mpesa.views.get_mpesa_callback_secret",
            return_value=self.callback_secret,
        )

        self.mock_callback_secret = (
            self.callback_secret_patcher.start()
        )

        self.addCleanup(
            self.callback_secret_patcher.stop
        )

    @patch("mpesa.views.process_stk_callback")
    def test_callback_accepts_unauthenticated_request(
        self,
        mock_process,
    ):
        mock_process.return_value = {
            "ResultCode": 0,
            "ResultDesc": "Accepted",
        }

        payload = {
            "Body": {
                "stkCallback": {
                    "CheckoutRequestID": "CHECKOUT_CALLBACK_API_001",
                },
            },
        }

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["ResultCode"],
            0,
        )

        mock_process.assert_called_once_with(payload)

    @patch("mpesa.views.process_stk_callback")
    def test_callback_with_invalid_secret_returns_404(
        self,
        mock_process,
    ):
        invalid_url = reverse(
            "mpesa:stk_callback",
            kwargs={
                "callback_secret": "incorrect-callback-secret-123456789",
            },
        )

        payload = {
            "Body": {
                "stkCallback": {
                    "CheckoutRequestID": "CHECKOUT_INVALID_SECRET",
                },
            },
        }

        response = self.client.post(
            invalid_url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        mock_process.assert_not_called()

    @patch("mpesa.views.process_stk_callback")
    def test_callback_without_configured_secret_returns_404(
        self,
        mock_process,
    ):
        self.mock_callback_secret.side_effect = (
            MpesaConfigurationError(
                "MPESA_CALLBACK_SECRET is not configured."
            )
        )

        payload = {
            "Body": {
                "stkCallback": {
                    "CheckoutRequestID": "CHECKOUT_NO_SECRET",
                },
            },
        }

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        mock_process.assert_not_called()

    @patch("mpesa.views.process_stk_callback")
    def test_callback_service_error_returns_400(
        self,
        mock_process,
    ):
        mock_process.side_effect = MpesaServiceError(
            "Unknown checkout request."
        )

        payload = {
            "Body": {
                "stkCallback": {
                    "CheckoutRequestID": "UNKNOWN_CHECKOUT",
                },
            },
        }

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            response.data["ResultCode"],
            1,
        )

    @patch("mpesa.views.process_stk_callback")
    def test_callback_unexpected_error_returns_500(
        self,
        mock_process,
    ):
        mock_process.side_effect = RuntimeError(
            "Unexpected callback error."
        )

        payload = {
            "Body": {
                "stkCallback": {
                    "CheckoutRequestID": "CHECKOUT_ERROR",
                },
            },
        }

        response = self.client.post(
            self.url,
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

        self.assertEqual(
            response.data["ResultCode"],
            1,
        )

    @patch("mpesa.views.process_stk_callback")
    def test_callback_invalid_payload_returns_400(
        self,
        mock_process,
    ):
        response = self.client.post(
            self.url,
            ["invalid", "callback"],
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            response.data["ResultCode"],
            1,
        )

        mock_process.assert_not_called()
