from decimal import Decimal, InvalidOperation

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

import endpoints
from api_client import APIError, api_client
from async_helpers import RequestGuard, handle_api_error
from formatters import extract_results, format_currency, to_decimal
from notifications import Notification
from receipts import show_receipt
from settings_store import settings_store
from ui_widgets import (
    DebouncedSearchBar,
    EmptyStateOverlay,
    create_table,
    make_table_item,
    set_table_rows,
)


PAYMENT_METHODS = ("CASH", "MPESA", "CARD")
RIGHT_ALIGN = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


class CheckoutDialog(QDialog):

    def __init__(self, sale_reference, balance, parent=None):
        super().__init__(parent)

        self.sale_reference = sale_reference
        self.balance = to_decimal(balance)
        self.payment_payload = None
        self.cash_tendered = None
        self.change_due = Decimal("0.00")

        self.setWindowTitle("Customer Checkout")
        self.setMinimumWidth(460)
        self.setModal(True)

        self.setStyleSheet("""
            QLabel#balanceCaption {
                color: #64748B;
                font-size: 11px;
                font-weight: 700;
            }
            QLabel#balanceAmount {
                color: #1D4ED8;
                font-size: 25px;
                font-weight: 700;
            }
        """)

        self.build_ui()

    def build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        heading = QLabel("Complete Customer Sale")
        heading.setObjectName("checkoutHeading")

        subtitle = QLabel(f"Sale reference: {self.sale_reference}")
        subtitle.setObjectName("muted")

        layout.addWidget(heading)
        layout.addWidget(subtitle)

        balance_card = QFrame()
        balance_card.setObjectName("balanceCard")

        balance_layout = QVBoxLayout(balance_card)
        balance_layout.setContentsMargins(16, 14, 16, 14)
        balance_layout.setSpacing(4)

        balance_caption = QLabel("OUTSTANDING BALANCE")
        balance_caption.setObjectName("balanceCaption")

        balance_amount = QLabel(format_currency(self.balance))
        balance_amount.setObjectName("balanceAmount")

        balance_layout.addWidget(balance_caption)
        balance_layout.addWidget(balance_amount)
        layout.addWidget(balance_card)

        form = QFormLayout()
        form.setSpacing(12)

        self.method_combo = QComboBox()
        self.method_combo.addItems(PAYMENT_METHODS)

        currency = settings_store.currency_symbol

        self.amount_input = QLineEdit()
        self.amount_input.setPlaceholderText("Enter amount to apply")
        self.amount_input.setText(f"{self.balance:.2f}")

        self.tendered_label = QLabel(f"Cash Tendered ({currency})")
        self.tendered_input = QLineEdit()
        self.tendered_input.setPlaceholderText("Optional: e.g. 1000.00")

        self.reference_label = QLabel("Transaction Reference")
        self.reference_input = QLineEdit()
        self.reference_input.setPlaceholderText("M-Pesa code or card ref (optional)")

        form.addRow("Payment Method", self.method_combo)
        form.addRow(f"Amount Applied ({currency})", self.amount_input)
        form.addRow(self.tendered_label, self.tendered_input)
        form.addRow(self.reference_label, self.reference_input)
        layout.addLayout(form)

        # Quick-cash preset buttons (shown for CASH)
        self.quick_cash_widget = QWidget()
        quick_cash_layout = QHBoxLayout(self.quick_cash_widget)
        quick_cash_layout.setContentsMargins(0, 0, 0, 0)
        quick_cash_layout.setSpacing(6)

        exact_btn = QPushButton("Exact")
        exact_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        exact_btn.clicked.connect(self._set_exact_cash)
        quick_cash_layout.addWidget(exact_btn)

        for denom in (100, 200, 500, 1000, 2000):
            if Decimal(denom) >= self.balance:
                btn = QPushButton(f"{denom:,}")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.clicked.connect(
                    lambda _checked=False, d=denom: self._set_tendered(d)
                )
                quick_cash_layout.addWidget(btn)

        quick_cash_layout.addStretch()
        layout.addWidget(self.quick_cash_widget)

        # Live change-due card (shown for CASH)
        self.change_card = QFrame()
        self.change_card.setObjectName("changeDueCard")
        change_layout = QHBoxLayout(self.change_card)
        change_layout.setContentsMargins(16, 10, 16, 10)

        change_title = QLabel("CHANGE DUE")
        change_title.setObjectName("changeDueTitle")
        self.change_value_label = QLabel(format_currency(0))
        self.change_value_label.setObjectName("changeDueValue")

        change_layout.addWidget(change_title)
        change_layout.addStretch()
        change_layout.addWidget(self.change_value_label)
        layout.addWidget(self.change_card)

        hint = QLabel(
            "For split payments, lower the Amount Applied to record a partial "
            "payment, then click Complete Sale again for the remaining balance."
        )
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )

        self.pay_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.pay_button.setObjectName("successButton")
        self.pay_button.setMinimumHeight(40)
        self.pay_button.setCursor(Qt.CursorShape.PointingHandCursor)

        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel_button.setText("Cancel")
        cancel_button.setMinimumHeight(40)
        cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)

        self.method_combo.currentTextChanged.connect(self._on_method_changed)
        self.amount_input.textChanged.connect(self._update_payment_state)
        self.tendered_input.textChanged.connect(self._update_payment_state)

        self._on_method_changed(self.method_combo.currentText())
        self._update_payment_state()

        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _set_exact_cash(self):
        self.amount_input.setText(f"{self.balance:.2f}")
        self.tendered_input.setText(f"{self.balance:.2f}")

    def _set_tendered(self, amount):
        self.tendered_input.setText(f"{Decimal(amount):.2f}")

    def _on_method_changed(self, method):
        is_cash = method == "CASH"
        self.tendered_label.setVisible(is_cash)
        self.tendered_input.setVisible(is_cash)
        self.quick_cash_widget.setVisible(is_cash)
        self.change_card.setVisible(is_cash)

        if is_cash:
            self.reference_input.setPlaceholderText("Optional note")
        elif method == "MPESA":
            self.reference_input.setPlaceholderText("e.g. SHK7A9B2C1")
        else:
            self.reference_input.setPlaceholderText("Card slip / approval code")

        self._update_payment_state()

    def _parse_amount(self, text):
        raw = text.strip().replace(",", "").replace(" ", "")
        if not raw:
            return None
        try:
            return Decimal(raw)
        except (InvalidOperation, TypeError, ValueError):
            return None

    def _update_payment_state(self, _value=None):
        applied = self._parse_amount(self.amount_input.text()) or Decimal("0")
        if applied >= self.balance - Decimal("0.009"):
            self.pay_button.setText("Pay & Complete Sale")
        else:
            self.pay_button.setText("Record Partial Payment")

        if self.method_combo.currentText() == "CASH":
            tendered = self._parse_amount(self.tendered_input.text())
            if tendered is not None and tendered >= applied:
                change = (tendered - applied).quantize(Decimal("0.01"))
                self.change_value_label.setText(format_currency(change))
                self.change_value_label.setStyleSheet("")
            elif tendered is not None and tendered < applied:
                shortfall = (applied - tendered).quantize(Decimal("0.01"))
                self.change_value_label.setText(f"Short {format_currency(shortfall)}")
                self.change_value_label.setStyleSheet("color: #DC2626;")
            else:
                self.change_value_label.setText(format_currency(0))
                self.change_value_label.setStyleSheet("")

    def _validate_and_accept(self):
        parsed_applied = self._parse_amount(self.amount_input.text())
        if parsed_applied is None or parsed_applied <= Decimal("0"):
            Notification.warning(
                self,
                "Invalid Payment",
                "Enter an amount greater than zero.",
            )
            self.amount_input.setFocus()
            return

        payment_amount = parsed_applied.quantize(Decimal("0.01"))

        if payment_amount > self.balance + Decimal("0.009"):
            Notification.warning(
                self,
                "Invalid Payment",
                "The payment cannot exceed the outstanding balance.",
            )
            self.amount_input.setFocus()
            return

        method = self.method_combo.currentText()
        if method == "CASH":
            tendered = self._parse_amount(self.tendered_input.text())
            if tendered is not None:
                if tendered < payment_amount - Decimal("0.009"):
                    Notification.warning(
                        self,
                        "Insufficient Cash",
                        "Cash tendered is less than the amount applied.",
                    )
                    self.tendered_input.setFocus()
                    return
                self.cash_tendered = tendered.quantize(Decimal("0.01"))
                self.change_due = max(
                    Decimal("0.00"), self.cash_tendered - payment_amount
                ).quantize(Decimal("0.01"))
            else:
                self.cash_tendered = None
                self.change_due = Decimal("0.00")

        self.payment_payload = {
            "method": method,
            "amount": str(payment_amount),
            "reference": self.reference_input.text().strip(),
        }
        self.accept()


class POSPage(QWidget):

    def __init__(self, token=None, username="User", parent=None):
        super().__init__(parent)

        self.token = token
        self.username = username

        self.sale_id = None
        self.sale_reference = None
        self.cart = []
        self.payments = []
        self.sale_data = {}
        self._last_cash_tendered = None
        self._last_change_due = None

        self.subtotal = 0.0
        self.total_amount = 0.0
        self.total_paid = 0.0
        self.balance = 0.0

        self.starting_sale = False
        self.processing_product = False
        self.processing_checkout = False
        self._search_guard = RequestGuard()

        self.setObjectName("pageRoot")
        self.setMinimumSize(900, 560)

        self.apply_styles()
        self.build_interface()
        self.setup_shortcuts()
        self.set_sale_status("STARTING SALE...", "loading")
        self.update_sale_controls()

        QTimer.singleShot(100, self.start_new_sale)

    def apply_styles(self):
        self.setStyleSheet("""
            QFrame#cashierCard {
                background-color: #EFF6FF;
                border: 1px solid #DBEAFE;
                border-radius: 8px;
            }
            QFrame#posSummaryCard {
                background-color: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 9px;
            }
            QFrame#divider {
                background-color: #E2E8F0;
                max-height: 1px;
                border: none;
            }
            QLabel#cashierCaption {
                color: #64748B;
                font-size: 9px;
                font-weight: 700;
            }
            QLabel#cashierName {
                color: #1D4ED8;
                font-size: 12px;
                font-weight: 700;
            }
            QLabel#saleStatus {
                padding: 8px 12px;
                border-radius: 7px;
                font-size: 11px;
                font-weight: 700;
                background-color: #F1F5F9;
                color: #64748B;
            }
            QLabel#saleStatus[status="active"] {
                background-color: #DCFCE7;
                color: #15803D;
            }
            QLabel#saleStatus[status="loading"] {
                background-color: #FEF3C7;
                color: #B45309;
            }
            QLabel#saleStatus[status="error"] {
                background-color: #FEE2E2;
                color: #B91C1C;
            }
            QLabel#summaryCaption {
                color: #64748B;
                font-size: 12px;
            }
            QLabel#summaryValue {
                color: #172033;
                font-size: 14px;
                font-weight: 700;
            }
            QLabel#totalCaption {
                color: #172033;
                font-size: 13px;
                font-weight: 700;
            }
            QLabel#totalValue {
                color: #1D4ED8;
                font-size: 24px;
                font-weight: 800;
            }
            QLabel#balanceValue {
                color: #DC2626;
                font-size: 20px;
                font-weight: 800;
            }
            QLabel#cartCount {
                background-color: #EFF6FF;
                color: #1D4ED8;
                padding: 4px 10px;
                border-radius: 10px;
                font-size: 11px;
                font-weight: 700;
            }
            QPushButton#cartQtyButton {
                background-color: #EFF6FF;
                color: #1D4ED8;
                padding: 1px;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton#cartQtyButton:hover {
                background-color: #DBEAFE;
            }
            QPushButton#cartRemoveButton {
                background-color: #FEE2E2;
                color: #B91C1C;
                padding: 2px 4px;
                font-size: 10px;
                font-weight: 700;
            }
            QPushButton#cartRemoveButton:hover {
                background-color: #FECACA;
            }
            QSplitter::handle {
                background: transparent;
                width: 10px;
            }
        """)

    def set_sale_status(self, text, state="idle"):
        self.sale_label.setText(text)
        self.sale_label.setProperty("status", state)
        self.sale_label.style().unpolish(self.sale_label)
        self.sale_label.style().polish(self.sale_label)
        self.sale_label.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "cart_table"):
            QTimer.singleShot(0, self.adjust_responsive_layout)

    def adjust_responsive_layout(self):
        if not hasattr(self, "cart_table"):
            return

        available_width = self.cart_table.viewport().width()
        if available_width <= 0:
            return

        if available_width >= 520:
            qty_width, price_width, total_width, actions_width = 52, 86, 96, 158
            button_size, remove_width, button_gap = 28, 74, 4
        elif available_width >= 430:
            qty_width, price_width, total_width, actions_width = 46, 74, 84, 138
            button_size, remove_width, button_gap = 25, 64, 3
        else:
            qty_width, price_width, total_width, actions_width = 42, 64, 72, 124
            button_size, remove_width, button_gap = 23, 58, 2

        fixed_width = qty_width + price_width + total_width + actions_width
        product_width = available_width - fixed_width

        if product_width < 80:
            difference = 80 - product_width
            actions_reduction = min(difference, actions_width - 116)
            actions_width -= actions_reduction
            difference -= actions_reduction

            if difference > 0:
                total_reduction = min(difference, total_width - 65)
                total_width -= total_reduction
                difference -= total_reduction

            if difference > 0:
                price_reduction = min(difference, price_width - 55)
                price_width -= price_reduction

        self.cart_table.setColumnWidth(1, qty_width)
        self.cart_table.setColumnWidth(2, price_width)
        self.cart_table.setColumnWidth(3, total_width)
        self.cart_table.setColumnWidth(4, actions_width)
        self.cart_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )

        for row in range(self.cart_table.rowCount()):
            widget = self.cart_table.cellWidget(row, 4)
            if widget is None:
                continue

            buttons = widget.findChildren(QPushButton)
            if len(buttons) != 3:
                continue

            buttons[0].setFixedSize(button_size, button_size)
            buttons[1].setFixedSize(button_size, button_size)
            buttons[2].setFixedSize(remove_width, button_size)

            layout = widget.layout()
            if layout is not None:
                layout.setSpacing(button_gap)

    def _add_summary_row(self, layout, caption_text, caption_obj, value_obj):
        row = QHBoxLayout()

        caption = QLabel(caption_text)
        caption.setObjectName(caption_obj)

        value_label = QLabel(format_currency(0))
        value_label.setObjectName(value_obj)

        row.addWidget(caption)
        row.addStretch()
        row.addWidget(value_label)
        layout.addLayout(row)
        return value_label

    def build_interface(self):
        main = QVBoxLayout(self)
        main.setContentsMargins(0, 10, 0, 0)
        main.setSpacing(12)

        header = QFrame()
        header.setObjectName("card")

        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(16, 10, 16, 10)
        header_layout.setSpacing(12)

        title_section = QVBoxLayout()
        title_section.setSpacing(2)

        register_title = QLabel("Active Register")
        register_title.setObjectName("sectionTitle")

        register_subtitle = QLabel(
            "Scan barcodes, adjust quantities, and process payments.  "
            "(Ctrl+F Search  •  F9 Checkout  •  Ctrl+N New Sale)"
        )
        register_subtitle.setObjectName("muted")

        title_section.addWidget(register_title)
        title_section.addWidget(register_subtitle)

        header_layout.addLayout(title_section)
        header_layout.addStretch()

        cashier_frame = QFrame()
        cashier_frame.setObjectName("cashierCard")

        cashier_layout = QVBoxLayout(cashier_frame)
        cashier_layout.setContentsMargins(13, 6, 13, 6)
        cashier_layout.setSpacing(1)

        cashier_caption = QLabel("CASHIER")
        cashier_caption.setObjectName("cashierCaption")

        cashier_name = QLabel(self.username)
        cashier_name.setObjectName("cashierName")

        cashier_layout.addWidget(cashier_caption)
        cashier_layout.addWidget(cashier_name)
        header_layout.addWidget(cashier_frame)

        self.sale_label = QLabel("STARTING SALE...")
        self.sale_label.setObjectName("saleStatus")
        header_layout.addWidget(self.sale_label)

        main.addWidget(header)

        content = QSplitter(Qt.Orientation.Horizontal)
        content.setChildrenCollapsible(False)
        content.setHandleWidth(10)

        left = QFrame()
        left.setObjectName("panel")

        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(16, 16, 16, 16)
        left_layout.setSpacing(10)

        product_header = QHBoxLayout()
        product_heading = QVBoxLayout()
        product_heading.setSpacing(2)

        product_title = QLabel("Products")
        product_title.setObjectName("sectionTitle")

        product_subtitle = QLabel("Search by name or scan a barcode.")
        product_subtitle.setObjectName("muted")

        product_heading.addWidget(product_title)
        product_heading.addWidget(product_subtitle)

        product_header.addLayout(product_heading)
        product_header.addStretch()

        shortcut_hint = QLabel("Ctrl + F  Search")
        shortcut_hint.setObjectName("muted")
        product_header.addWidget(shortcut_hint)
        left_layout.addLayout(product_header)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)

        self.search_input = DebouncedSearchBar(
            placeholder="Scan barcode or type product name...",
            delay_ms=300,
        )
        self.search_input.setMinimumHeight(42)
        self.search_input.textChanged.connect(self.on_search_text_changed)
        self.search_input.search_triggered.connect(
            lambda _q: self.search_product(show_feedback=False)
        )

        self.search_button = QPushButton("Search")
        self.search_button.setObjectName("primaryButton")
        self.search_button.setMinimumHeight(42)
        self.search_button.setMinimumWidth(90)
        self.search_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_button.clicked.connect(
            lambda: self.search_product(show_feedback=True)
        )

        search_row.addWidget(self.search_input, 1)
        search_row.addWidget(self.search_button)
        left_layout.addLayout(search_row)

        results_heading = QHBoxLayout()

        results_title = QLabel("Matching Products")
        results_title.setObjectName("sectionTitle")

        self.results_count_label = QLabel("0 products")
        self.results_count_label.setObjectName("muted")

        results_heading.addWidget(results_title)
        results_heading.addStretch()
        results_heading.addWidget(self.results_count_label)
        left_layout.addLayout(results_heading)

        self.product_results = create_table(
            ["IMAGE", "PRODUCT", "BARCODE", f"PRICE ({settings_store.currency_symbol.upper()})", "STOCK"],
            resize_modes={
                0: QHeaderView.ResizeMode.Fixed,
                1: QHeaderView.ResizeMode.Stretch,
                2: QHeaderView.ResizeMode.Fixed,
                3: QHeaderView.ResizeMode.Fixed,
                4: QHeaderView.ResizeMode.Fixed,
            },
            row_height=80,
        )
        self.product_results.setColumnWidth(0, 88)
        self.product_results.setColumnWidth(2, 130)
        self.product_results.setColumnWidth(3, 110)
        self.product_results.setColumnWidth(4, 70)
        self.product_results.setIconSize(QSize(72, 72))
        self.product_results.setShowGrid(False)
        self.product_results.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.product_results.cellClicked.connect(self.add_product_from_row)

        self.products_empty = EmptyStateOverlay(
            self.product_results,
            title="Scan a barcode or search products",
            subtitle="Matching items will appear here for quick addition.",
        )
        self.products_empty.show_empty()

        left_layout.addWidget(self.product_results, 1)

        footer_hint = QLabel(
            "Tip: Click any product to add it to the current sale. "
            "Double-click a cart item's QTY cell to set an exact quantity."
        )
        footer_hint.setObjectName("muted")
        footer_hint.setWordWrap(True)
        left_layout.addWidget(footer_hint)

        right = QFrame()
        right.setObjectName("panel")

        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(16, 16, 16, 16)
        right_layout.setSpacing(10)

        cart_header = QHBoxLayout()

        cart_title = QLabel("Current Sale")
        cart_title.setObjectName("sectionTitle")

        self.cart_count_label = QLabel("0 items")
        self.cart_count_label.setObjectName("cartCount")

        cart_header.addWidget(cart_title)
        cart_header.addStretch()
        cart_header.addWidget(self.cart_count_label)
        right_layout.addLayout(cart_header)

        self.cart_table = create_table(
            ["PRODUCT", "QTY", "PRICE", "TOTAL", "ACTIONS"],
            resize_modes={
                0: QHeaderView.ResizeMode.Stretch,
                1: QHeaderView.ResizeMode.Fixed,
                2: QHeaderView.ResizeMode.Fixed,
                3: QHeaderView.ResizeMode.Fixed,
                4: QHeaderView.ResizeMode.Fixed,
            },
            row_height=54,
        )
        self.cart_table.setShowGrid(True)
        self.cart_table.setGridStyle(Qt.PenStyle.SolidLine)
        self.cart_table.setWordWrap(False)
        self.cart_table.setMinimumHeight(180)
        self.cart_table.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.cart_table.cellDoubleClicked.connect(self._on_cart_cell_double_clicked)

        self.cart_empty = EmptyStateOverlay(
            self.cart_table,
            title="Your cart is empty",
            subtitle="Scan a barcode or click a product on the left to begin.",
        )
        self.cart_empty.show_empty()

        right_layout.addWidget(self.cart_table, 1)

        summary_frame = QFrame()
        summary_frame.setObjectName("posSummaryCard")

        summary_layout = QVBoxLayout(summary_frame)
        summary_layout.setContentsMargins(14, 12, 14, 12)
        summary_layout.setSpacing(8)

        self.subtotal_label = self._add_summary_row(
            summary_layout, "Subtotal", "summaryCaption", "summaryValue"
        )
        self.total_label = self._add_summary_row(
            summary_layout, "TOTAL", "totalCaption", "totalValue"
        )

        separator = QFrame()
        separator.setObjectName("divider")
        separator.setFrameShape(QFrame.Shape.HLine)
        summary_layout.addWidget(separator)

        self.paid_label = self._add_summary_row(
            summary_layout, "Paid", "summaryCaption", "summaryValue"
        )
        self.balance_label = self._add_summary_row(
            summary_layout, "BALANCE DUE", "totalCaption", "balanceValue"
        )
        right_layout.addWidget(summary_frame)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self.void_button = QPushButton("Void / Clear")
        self.void_button.setObjectName("dangerSoftButton")
        self.void_button.setMinimumHeight(42)
        self.void_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.void_button.clicked.connect(self.void_current_sale)

        self.new_sale_button = QPushButton("New Sale")
        self.new_sale_button.setMinimumHeight(42)
        self.new_sale_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_sale_button.clicked.connect(self.start_new_sale)

        self.checkout_button = QPushButton("Complete Sale  (F9)")
        self.checkout_button.setObjectName("successButton")
        self.checkout_button.setMinimumHeight(42)
        self.checkout_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.checkout_button.clicked.connect(self.complete_sale)

        action_row.addWidget(self.void_button)
        action_row.addWidget(self.new_sale_button)
        action_row.addWidget(self.checkout_button, 1)
        right_layout.addLayout(action_row)

        content.addWidget(left)
        content.addWidget(right)
        content.setStretchFactor(0, 55)
        content.setStretchFactor(1, 45)
        content.setSizes([640, 520])

        main.addWidget(content, 1)

        QTimer.singleShot(100, self.adjust_responsive_layout)

    def setup_shortcuts(self):
        self.search_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        self.search_shortcut.activated.connect(self.focus_search)

        self.checkout_shortcut = QShortcut(QKeySequence("F9"), self)
        self.checkout_shortcut.activated.connect(self.complete_sale)

        self.new_sale_shortcut = QShortcut(QKeySequence("Ctrl+N"), self)
        self.new_sale_shortcut.activated.connect(self.start_new_sale)

    def focus_search(self):
        self.search_input.setFocus()
        self.search_input.selectAll()

    def update_sale_controls(self):
        active = self.sale_id is not None

        self.checkout_button.setEnabled(
            active and bool(self.cart) and not self.processing_checkout
        )
        self.void_button.setEnabled(
            active
            and bool(self.cart)
            and self.total_paid <= 0.009
            and not self.processing_product
            and not self.processing_checkout
        )
        self.new_sale_button.setEnabled(
            not active and not self.starting_sale and not self.processing_checkout
        )
        self.search_button.setEnabled(active and not self.processing_product)
        self.search_input.setEnabled(active)

    def _apply_sale_data(self, data):
        if not isinstance(data, dict):
            return
        self.sale_id = data["id"]
        self.sale_reference = data.get("reference", "")
        self.sale_data = data
        self.cart = data.get("items", [])
        self.payments = data.get("payments", [])
        self.set_sale_status(f"SALE: {self.sale_reference}", "active")
        self.refresh_cart()

    def start_new_sale(self):
        if self.sale_id is not None or self.starting_sale:
            return

        self.starting_sale = True
        self._last_cash_tendered = None
        self._last_change_due = None
        self.set_sale_status("STARTING SALE...", "loading")
        self.update_sale_controls()

        def on_success(data):
            self._apply_sale_data(data)
            self.focus_search()

        def on_error(err: APIError):
            self.set_sale_status("SALE NOT STARTED", "error")
            handle_api_error(self, "POS Error", err)

        def on_finished():
            self.starting_sale = False
            self.update_sale_controls()

        api_client.post(
            endpoints.POS_SALES,
            timeout=10,
            owner=self,
            on_success=on_success,
            on_error=on_error,
            on_finished=on_finished,
        )

    def on_search_text_changed(self, text):
        if not text.strip():
            self._search_guard.next()
            self.product_results.setRowCount(0)
            self.results_count_label.setText("0 products")
            self.products_empty.show_empty(
                title="Scan a barcode or search products",
                subtitle="Matching items will appear here for quick addition.",
            )

    def search_product(self, show_feedback=True):
        query = self.search_input.text().strip()
        if not query or self.sale_id is None:
            return

        generation = self._search_guard.next()

        def on_success(result):
            if not self._search_guard.is_current(generation):
                return

            products = extract_results(result)
            rows = [
                [
                    make_table_item("No image", align=Qt.AlignmentFlag.AlignCenter),
                    make_table_item(product.get("name", "")),
                    make_table_item(
                        str(product.get("barcode") or "-"),
                        align=Qt.AlignmentFlag.AlignCenter,
                    ),
                    make_table_item(
                        f'{float(product.get("selling_price", 0)):,.2f}',
                        align=RIGHT_ALIGN,
                    ),
                    make_table_item(
                        str(product.get("current_stock", 0)),
                        align=Qt.AlignmentFlag.AlignCenter,
                    ),
                ]
                for product in products
            ]

            set_table_rows(self.product_results, rows, row_data=products)

            for row, product in enumerate(products):
                self.product_results.setRowHeight(row, 80)
                image_url = product.get("image") or product.get("image_url")
                if image_url:
                    self.load_product_thumbnail(image_url, row, generation)

            self.results_count_label.setText(f"{len(products)} products")

            if products:
                self.products_empty.hide_overlay()
                self.product_results.selectRow(0)
                exact_barcode_product = next(
                    (
                        p for p in products
                        if str(p.get("barcode") or "").strip() == query
                    ),
                    None,
                )
                if exact_barcode_product is not None:
                    self.add_product_from_data(exact_barcode_product)
            else:
                self.products_empty.show_empty(
                    title="No matching products",
                    subtitle=f'Nothing matched "{query}". Try another name or barcode.',
                )
                if show_feedback:
                    Notification.information(
                        self, "Product Search", "No matching products found."
                    )

        def on_error(err: APIError):
            if self._search_guard.is_current(generation):
                handle_api_error(self, "POS Error", err)

        api_client.get(
            endpoints.POS_PRODUCTS,
            params={"q": query},
            timeout=10,
            owner=self,
            on_success=on_success,
            on_error=on_error,
        )

    def load_product_thumbnail(self, image_url, row, generation):
        def on_success(pixmap: QPixmap):
            if (
                not self._search_guard.is_current(generation)
                or row >= self.product_results.rowCount()
            ):
                return
            item = self.product_results.item(row, 0)
            if item is None:
                return
            item.setText("")
            item.setIcon(QIcon(pixmap))

        api_client.get_pixmap(
            image_url,
            size=72,
            timeout=5,
            owner=self,
            on_success=on_success,
        )

    def add_product_from_row(self, row, _column):
        if self.processing_product:
            return

        item = self.product_results.item(row, 0)
        if item is None:
            return

        product = item.data(Qt.ItemDataRole.UserRole)
        if product:
            self.add_product_from_data(product)

    def _mutate_cart(
        self,
        request_fn,
        url,
        payload=None,
        clear_search=False,
        refocus_search=False,
    ):
        if self.sale_id is None or self.processing_product:
            return

        self.processing_product = True
        self.update_sale_controls()

        def on_success(_data):
            if clear_search:
                self.search_input.clear()
            self.load_sale()
            if refocus_search:
                self.focus_search()

        def on_finished():
            self.processing_product = False
            self.update_sale_controls()
            if refocus_search and self.sale_id is not None:
                self.search_input.setFocus()

        kwargs = {
            "timeout": 10,
            "owner": self,
            "on_success": on_success,
            "on_error": lambda err: handle_api_error(self, "POS Error", err),
            "on_finished": on_finished,
        }
        if payload is not None:
            kwargs["json"] = payload

        request_fn(url, **kwargs)

    def add_product_from_data(self, product):
        if self.sale_id is None or self.processing_product:
            return

        barcode = product.get("barcode")
        if not barcode:
            Notification.warning(
                self,
                "Missing Barcode",
                "This product does not have a barcode.",
            )
            return

        self._mutate_cart(
            api_client.post,
            endpoints.pos_sale_items(self.sale_id),
            payload={"barcode": barcode, "quantity": "1"},
            clear_search=True,
            refocus_search=True,
        )

    def load_sale(self, on_complete=None):
        if self.sale_id is None:
            if callable(on_complete):
                on_complete()
            return

        def on_success(sale):
            self._apply_sale_data(sale)
            if callable(on_complete):
                on_complete()

        def on_error(err: APIError):
            handle_api_error(self, "POS Error", err)
            if callable(on_complete):
                on_complete()

        api_client.get(
            endpoints.pos_sale_detail(self.sale_id),
            timeout=10,
            owner=self,
            on_success=on_success,
            on_error=on_error,
        )

    def _on_cart_cell_double_clicked(self, row, col):
        if col != 1 or row < 0 or row >= len(self.cart):
            return
        if self.sale_id is None or self.processing_product:
            return

        item = self.cart[row]
        current_qty = float(item.get("quantity", 1))
        product_name = item.get("product_name", "Item")

        new_qty, ok = QInputDialog.getDouble(
            self,
            "Set Quantity",
            f"Enter quantity for {product_name}:",
            value=current_qty,
            minValue=0.001,
            maxValue=100000.0,
            decimals=3,
        )
        if not ok or abs(new_qty - current_qty) < 0.0001:
            return

        qty_str = str(int(new_qty)) if float(new_qty).is_integer() else f"{new_qty:g}"
        self._mutate_cart(
            api_client.patch,
            endpoints.pos_sale_item_detail(self.sale_id, item["id"]),
            payload={"quantity": qty_str},
        )

    def change_quantity(self, item_id, current_quantity, change):
        new_quantity = float(current_quantity) + change
        if new_quantity <= 0:
            return

        self._mutate_cart(
            api_client.patch,
            endpoints.pos_sale_item_detail(self.sale_id, item_id),
            payload={"quantity": str(new_quantity)},
        )

    def remove_cart_item(self, item_id, product_name):
        if self.sale_id is None or self.processing_product:
            return

        answer = Notification.question(
            self,
            "Remove Product",
            f"Remove {product_name} from this sale?",
            buttons=QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        self._mutate_cart(
            api_client.delete,
            endpoints.pos_sale_item_detail(self.sale_id, item_id),
        )

    def void_current_sale(self):
        if self.sale_id is None or not self.cart or self.processing_product:
            return
        if self.total_paid > 0.009:
            Notification.warning(
                self,
                "Cannot Void",
                "This sale already has recorded payments and cannot be cleared.",
            )
            return

        answer = Notification.question(
            self,
            "Void Current Sale",
            f"Remove all {len(self.cart)} item(s) from sale {self.sale_reference}?",
            buttons=QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        item_ids = [item["id"] for item in self.cart]
        self.processing_product = True
        self.update_sale_controls()

        remaining = {"count": len(item_ids)}

        def _after_one():
            remaining["count"] -= 1
            if remaining["count"] <= 0:
                self.processing_product = False
                self.load_sale()
                self.focus_search()

        for item_id in item_ids:
            api_client.delete(
                endpoints.pos_sale_item_detail(self.sale_id, item_id),
                timeout=10,
                owner=self,
                on_success=lambda _d: _after_one(),
                on_error=lambda err: (handle_api_error(self, "POS Error", err), _after_one()),
            )

    def _create_cart_actions_cell(self, item_id, product_name, quantity):
        action_widget = QWidget()
        action_widget.setStyleSheet("background: transparent;")

        action_layout = QHBoxLayout(action_widget)
        action_layout.setContentsMargins(3, 2, 3, 2)
        action_layout.setSpacing(4)

        decrease_button = QPushButton("−")
        decrease_button.setObjectName("cartQtyButton")
        decrease_button.setToolTip("Decrease quantity")
        decrease_button.setCursor(Qt.CursorShape.PointingHandCursor)
        decrease_button.setEnabled(quantity > 1)
        decrease_button.clicked.connect(
            lambda checked=False, iid=item_id, qty=quantity:
            self.change_quantity(iid, qty, -1)
        )

        increase_button = QPushButton("+")
        increase_button.setObjectName("cartQtyButton")
        increase_button.setToolTip("Increase quantity")
        increase_button.setCursor(Qt.CursorShape.PointingHandCursor)
        increase_button.clicked.connect(
            lambda checked=False, iid=item_id, qty=quantity:
            self.change_quantity(iid, qty, 1)
        )

        remove_button = QPushButton("Remove")
        remove_button.setObjectName("cartRemoveButton")
        remove_button.setToolTip("Remove product from sale")
        remove_button.setCursor(Qt.CursorShape.PointingHandCursor)
        remove_button.clicked.connect(
            lambda checked=False, iid=item_id, name=product_name:
            self.remove_cart_item(iid, name)
        )

        action_layout.addWidget(decrease_button)
        action_layout.addWidget(increase_button)
        action_layout.addWidget(remove_button)
        return action_widget

    def refresh_cart(self):
        self.cart_table.clearContents()

        self.subtotal = float(self.sale_data.get("subtotal", 0))
        self.total_amount = float(
            self.sale_data.get("total_amount", self.subtotal)
        )
        self.total_paid = float(self.sale_data.get("total_paid", 0))
        self.balance = float(
            self.sale_data.get(
                "balance", max(self.total_amount - self.total_paid, 0)
            )
        )

        item_count = 0
        rows = []
        row_meta = []

        for item in self.cart:
            quantity = float(item.get("quantity", 0))
            unit_price = float(item.get("unit_price", 0))
            line_total = float(item.get("line_total", 0))
            item_count += quantity

            product_name = item.get("product_name", "")
            name_item = make_table_item(product_name)
            name_item.setToolTip(product_name)

            quantity_text = (
                str(int(quantity)) if quantity.is_integer() else str(quantity)
            )
            qty_item = make_table_item(quantity_text, align=Qt.AlignmentFlag.AlignCenter)
            qty_item.setToolTip("Double-click to set exact quantity")

            rows.append([
                name_item,
                qty_item,
                make_table_item(f"{unit_price:,.2f}", align=RIGHT_ALIGN),
                make_table_item(f"{line_total:,.2f}", align=RIGHT_ALIGN),
                make_table_item(""),
            ])
            row_meta.append((item["id"], product_name, quantity))

        set_table_rows(self.cart_table, rows, row_data=self.cart)

        for row, (item_id, product_name, quantity) in enumerate(row_meta):
            self.cart_table.setCellWidget(
                row,
                4,
                self._create_cart_actions_cell(item_id, product_name, quantity),
            )
            self.cart_table.setRowHeight(row, 54)

        self.cart_empty.set_visible_for_count(
            len(self.cart),
            title="Your cart is empty",
            subtitle="Scan a barcode or click a product on the left to begin.",
        )

        self.subtotal_label.setText(format_currency(self.subtotal))
        self.total_label.setText(format_currency(self.total_amount))
        self.paid_label.setText(format_currency(self.total_paid))
        self.balance_label.setText(format_currency(self.balance))
        self.cart_count_label.setText(f"{item_count:g} items")

        self.update_sale_controls()
        QTimer.singleShot(0, self.adjust_responsive_layout)

    def complete_sale(self):
        if self.sale_id is None:
            Notification.warning(self, "Checkout", "There is no active sale.")
            return

        if not self.cart:
            Notification.warning(
                self, "Checkout", "Add products before completing the sale."
            )
            return

        if self.processing_checkout:
            return

        self.open_checkout_dialog()

    def open_checkout_dialog(self):
        dialog = CheckoutDialog(self.sale_reference, self.balance, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.payment_payload:
            return

        if dialog.payment_payload.get("method") == "CASH":
            self._last_cash_tendered = dialog.cash_tendered
            self._last_change_due = dialog.change_due

        sale_id = self.sale_id
        self.processing_checkout = True
        self.update_sale_controls()

        def on_payment_success(_data):
            def after_reload():
                if self.balance <= 0.009:
                    self.finalize_sale()
                else:
                    self._finish_checkout()
                    Notification.success(
                        self,
                        f"Payment recorded successfully.\n\n"
                        f"Remaining balance: {format_currency(self.balance)}\n\n"
                        f"Click Complete Sale again to record the next payment.",
                        title="Payment Recorded",
                    )

            self.load_sale(on_complete=after_reload)

        def on_payment_error(err: APIError):
            handle_api_error(self, "POS Error", err)
            self.load_sale(on_complete=self._finish_checkout)

        api_client.post(
            endpoints.pos_sale_payments(sale_id),
            json=dialog.payment_payload,
            timeout=10,
            owner=self,
            on_success=on_payment_success,
            on_error=on_payment_error,
        )

    def _finish_checkout(self):
        self.processing_checkout = False
        self.update_sale_controls()

    def finalize_sale(self):
        if self.sale_id is None:
            self._finish_checkout()
            return

        sale_id = self.sale_id
        completed_reference = self.sale_reference
        completed_sale = dict(self.sale_data)
        completed_sale.setdefault("items", list(self.cart))
        completed_sale.setdefault("payments", list(self.payments))
        completed_sale.setdefault("cashier_name", self.username)
        tendered = self._last_cash_tendered
        change_due = self._last_change_due

        def on_success(response_data):
            if isinstance(response_data, dict):
                completed_sale.update(response_data)
                completed_sale.setdefault("items", list(self.cart))
                completed_sale.setdefault("payments", list(self.payments))

            self.sale_id = None
            self.sale_reference = None
            self.cart = []
            self.payments = []
            self.sale_data = {}
            self._last_cash_tendered = None
            self._last_change_due = None
            self.subtotal = 0.0
            self.total_amount = 0.0
            self.total_paid = 0.0
            self.balance = 0.0

            self._search_guard.next()
            self.search_input.clear()
            self.product_results.setRowCount(0)
            self.results_count_label.setText("0 products")
            self.products_empty.show_empty(
                title="Scan a barcode or search products",
                subtitle="Matching items will appear here for quick addition.",
            )
            self.cart_table.setRowCount(0)

            self.set_sale_status("NO ACTIVE SALE", "idle")
            self.refresh_cart()

            Notification.success(
                self,
                f"Sale {completed_reference} completed successfully.",
                title="Sale Completed",
            )

            show_receipt(
                completed_sale,
                parent=self,
                tendered=tendered,
                change_due=change_due,
            )

            self.start_new_sale()

        api_client.post(
            endpoints.pos_sale_complete(sale_id),
            timeout=10,
            owner=self,
            on_success=on_success,
            on_error=lambda err: handle_api_error(self, "POS Error", err),
            on_finished=self._finish_checkout,
        )