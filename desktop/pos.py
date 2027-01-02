from decimal import Decimal, InvalidOperation

from PySide6.QtCore import (
    QEvent,
    QEasingCurve,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDoubleValidator,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStyledItemDelegate,
    QStyle,
    QStyleOptionViewItem,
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
    AnimatedComboBox,
    DebouncedSearchBar,
    EmptyStateOverlay,
    create_table,
    make_table_item,
    set_table_rows,
)


PAYMENT_METHODS = ("CASH", "MPESA", "CARD")
RIGHT_ALIGN = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


class AnimatedProductDelegate(QStyledItemDelegate):
    """
    Animated hover and selection highlighting for POS product results.

    Hovered rows transition smoothly to a light blue background.
    Selected rows use a stronger blue background.
    """

    def __init__(self, parent=None):
        super().__init__(parent)

        self.active_row = -1
        self.progress = 0.0

        self.animation = QVariantAnimation(self)
        self.animation.setDuration(160)
        self.animation.setEasingCurve(
            QEasingCurve.Type.OutCubic
        )
        self.animation.valueChanged.connect(
            self._on_animation_value_changed
        )

    def animate_to(self, row):
        if row == self.active_row:
            return

        self.active_row = row

        self.animation.stop()
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.start()

    def _on_animation_value_changed(self, value):
        self.progress = float(value)

        view = self.parent()

        if view is not None:
            view.viewport().update()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Leave:
            self.animate_to(-1)

        return super().eventFilter(obj, event)

    @staticmethod
    def _blend_color(start, end, progress):
        progress = max(0.0, min(1.0, progress))

        return QColor(
            int(start.red() + (end.red() - start.red()) * progress),
            int(start.green() + (end.green() - start.green()) * progress),
            int(start.blue() + (end.blue() - start.blue()) * progress),
        )

    def paint(self, painter, option, index):
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)

        selected = bool(
            option.state & QStyle.StateFlag.State_Selected
        )

        hovered = index.row() == self.active_row

        painter.save()

        if selected:
            background = QColor("#2563EB")
            text_color = QColor("#FFFFFF")

        elif hovered:
            background = self._blend_color(
                QColor("#FFFFFF"),
                QColor("#DBEAFE"),
                self.progress,
            )
            text_color = QColor("#172033")

        else:
            background = QColor("#FFFFFF")
            text_color = QColor("#172033")

        rect = option.rect.adjusted(2, 2, -2, -2)

        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing,
            True,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(background)
        painter.drawRoundedRect(rect, 6, 6)

        option.state &= ~QStyle.StateFlag.State_Selected
        option.state &= ~QStyle.StateFlag.State_MouseOver
        option.backgroundBrush = Qt.BrushStyle.NoBrush

        option.palette.setColor(
            option.palette.ColorRole.Text,
            text_color,
        )
        option.palette.setColor(
            option.palette.ColorRole.HighlightedText,
            text_color,
        )

        painter.restore()

        super().paint(painter, option, index)


class QuantityStepperWidget(QWidget):
    """Inline `- [qty] +` editor for Current Sale rows."""

    step_requested = Signal(float)
    commit_requested = Signal(str)

    def __init__(self, quantity, parent=None):
        super().__init__(parent)
        self._current_qty = float(quantity)
        self._committed_text = self._format_qty(self._current_qty)

        self.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground,
            True,
        )
        self.setStyleSheet("background: transparent;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(3)

        self.minus_btn = QPushButton("−")
        self.minus_btn.setObjectName("cartQtyButton")
        self.minus_btn.setToolTip("Decrease quantity")
        self.minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.minus_btn.setFixedSize(24, 26)
        self.minus_btn.clicked.connect(
            lambda: self.step_requested.emit(-1.0)
        )

        self.qty_edit = QLineEdit(self._committed_text)
        self.qty_edit.setObjectName("cartQtyInput")
        self.qty_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qty_edit.setToolTip(
            "Type a quantity and press Enter to update"
        )
        self.qty_edit.setFixedHeight(26)
        self.qty_edit.setMinimumWidth(36)

        validator = QDoubleValidator(
            0.001,
            100000.0,
            3,
            self.qty_edit,
        )
        validator.setNotation(
            QDoubleValidator.Notation.StandardNotation
        )
        self.qty_edit.setValidator(validator)

        self.qty_edit.returnPressed.connect(self._emit_if_changed)
        self.qty_edit.editingFinished.connect(self._emit_if_changed)
        self.qty_edit.installEventFilter(self)

        self.plus_btn = QPushButton("+")
        self.plus_btn.setObjectName("cartQtyButton")
        self.plus_btn.setToolTip("Increase quantity")
        self.plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.plus_btn.setFixedSize(24, 26)
        self.plus_btn.clicked.connect(
            lambda: self.step_requested.emit(1.0)
        )

        layout.addWidget(self.minus_btn)
        layout.addWidget(self.qty_edit, 1)
        layout.addWidget(self.plus_btn)

        self.sync(quantity, enabled=True)

    @staticmethod
    def _format_qty(value):
        qty = float(value)
        return str(int(qty)) if qty.is_integer() else f"{qty:g}"

    def sync(self, quantity, enabled=True):
        self._current_qty = float(quantity)
        self._committed_text = self._format_qty(self._current_qty)

        if not self.qty_edit.hasFocus():
            self.qty_edit.blockSignals(True)
            self.qty_edit.setText(self._committed_text)
            self.qty_edit.blockSignals(False)

        self.minus_btn.setEnabled(
            enabled and self._current_qty > 1.0
        )
        self.plus_btn.setEnabled(enabled)
        self.qty_edit.setEnabled(enabled)

    def apply_compact_sizes(self, btn_size, input_width, spacing):
        self.minus_btn.setFixedSize(btn_size, btn_size)
        self.plus_btn.setFixedSize(btn_size, btn_size)
        self.qty_edit.setFixedHeight(btn_size)
        self.qty_edit.setMinimumWidth(input_width)

        if self.layout() is not None:
            self.layout().setSpacing(spacing)

    def eventFilter(self, obj, event):
        if (
            obj is self.qty_edit
            and event.type() == QEvent.Type.KeyPress
        ):
            if event.key() == Qt.Key.Key_Escape:
                self.qty_edit.setText(self._committed_text)
                self.qty_edit.clearFocus()
                return True

        return super().eventFilter(obj, event)

    def _emit_if_changed(self):
        raw = self.qty_edit.text().strip()

        if not raw:
            self.qty_edit.setText(self._committed_text)
            return

        try:
            parsed = Decimal(raw)
        except InvalidOperation:
            self.qty_edit.setText(self._committed_text)
            return

        if parsed <= Decimal("0"):
            self.qty_edit.setText(self._committed_text)
            return

        formatted = (
            str(int(parsed))
            if parsed == parsed.to_integral_value()
            else format(parsed.normalize(), "f")
        )

        if abs(float(parsed) - self._current_qty) < 1e-6:
            self.qty_edit.setText(self._committed_text)
            return

        self._committed_text = formatted
        self.commit_requested.emit(formatted)


class CheckoutDialog(QDialog):

    def __init__(self, sale_reference, balance, parent=None):
        super().__init__(parent)

        self.sale_reference = sale_reference
        self.balance = to_decimal(balance).quantize(
            Decimal("0.01")
        )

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
            QLabel#changeDueTitle {
                color: #64748B;
                font-size: 11px;
                font-weight: 700;
            }
            QLabel#changeDueValue {
                color: #15803D;
                font-size: 18px;
                font-weight: 800;
            }
        """)

        self.build_ui()

    def build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        heading = QLabel("Complete Customer Sale")
        heading.setObjectName("checkoutHeading")

        subtitle = QLabel(
            f"Sale reference: {self.sale_reference}"
        )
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

        balance_amount = QLabel(
            format_currency(self.balance)
        )
        balance_amount.setObjectName("balanceAmount")

        balance_layout.addWidget(balance_caption)
        balance_layout.addWidget(balance_amount)

        layout.addWidget(balance_card)

        form = QFormLayout()
        form.setSpacing(12)

        self.method_combo = AnimatedComboBox()
        self.method_combo.addItems(PAYMENT_METHODS)
        self.method_combo.setMinimumWidth(180)
        self.method_combo.setToolTip(
            "Select the customer's payment method."
        )

        currency = settings_store.currency_symbol

        self.amount_label = QLabel(
            f"Cash Received ({currency})"
        )

        self.amount_input = QLineEdit()
        self.amount_input.setPlaceholderText(
            "Enter actual amount received"
        )
        self.amount_input.setClearButtonEnabled(True)

        self.reference_label = QLabel(
            "Transaction Reference"
        )

        self.reference_input = QLineEdit()
        self.reference_input.setPlaceholderText(
            "M-Pesa code or card reference"
        )

        form.addRow("Payment Method", self.method_combo)
        form.addRow(
            self.amount_label,
            self.amount_input,
        )
        form.addRow(
            self.reference_label,
            self.reference_input,
        )

        layout.addLayout(form)

        self.quick_cash_widget = QWidget()

        quick_cash_layout = QHBoxLayout(
            self.quick_cash_widget
        )
        quick_cash_layout.setContentsMargins(0, 0, 0, 0)
        quick_cash_layout.setSpacing(6)

        exact_btn = QPushButton("Exact")
        exact_btn.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        exact_btn.clicked.connect(
            self._set_exact_cash
        )

        quick_cash_layout.addWidget(exact_btn)

        for denomination in (100, 200, 500, 1000, 2000):
            btn = QPushButton(f"{denomination:,}")
            btn.setCursor(
                Qt.CursorShape.PointingHandCursor
            )

            btn.clicked.connect(
                lambda _checked=False, amount=denomination:
                self._set_cash_amount(amount)
            )

            quick_cash_layout.addWidget(btn)

        quick_cash_layout.addStretch()
        layout.addWidget(self.quick_cash_widget)

        self.change_card = QFrame()
        self.change_card.setObjectName("changeDueCard")

        change_layout = QHBoxLayout(self.change_card)
        change_layout.setContentsMargins(16, 10, 16, 10)

        change_title = QLabel("CHANGE DUE")
        change_title.setObjectName("changeDueTitle")

        self.change_value_label = QLabel(
            format_currency(0)
        )
        self.change_value_label.setObjectName(
            "changeDueValue"
        )

        change_layout.addWidget(change_title)
        change_layout.addStretch()
        change_layout.addWidget(
            self.change_value_label
        )

        layout.addWidget(self.change_card)

        self.payment_hint = QLabel()
        self.payment_hint.setWordWrap(True)
        self.payment_hint.setObjectName("muted")
        layout.addWidget(self.payment_hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )

        self.pay_button = buttons.button(
            QDialogButtonBox.StandardButton.Ok
        )
        self.pay_button.setObjectName("successButton")
        self.pay_button.setMinimumHeight(40)
        self.pay_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        cancel_button = buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        )
        cancel_button.setText("Cancel")
        cancel_button.setMinimumHeight(40)
        cancel_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        self.method_combo.currentTextChanged.connect(
            self._on_method_changed
        )

        self.amount_input.textChanged.connect(
            self._update_payment_state
        )

        buttons.accepted.connect(
            self._validate_and_accept
        )
        buttons.rejected.connect(self.reject)

        self._on_method_changed(
            self.method_combo.currentText()
        )

        layout.addWidget(buttons)

    def _parse_amount(self, text):
        raw = (
            text.strip()
            .replace(",", "")
            .replace(" ", "")
        )

        if not raw:
            return None

        try:
            amount = Decimal(raw)

            if not amount.is_finite():
                return None

            return amount

        except (
            InvalidOperation,
            TypeError,
            ValueError,
        ):
            return None

    @staticmethod
    def _money(amount):
        return Decimal(amount).quantize(
            Decimal("0.01")
        )

    def _set_exact_cash(self):
        self.amount_input.setText(
            f"{self.balance:.2f}"
        )
        self.amount_input.setFocus()

    def _set_cash_amount(self, amount):
        self.amount_input.setText(
            f"{Decimal(amount):.2f}"
        )
        self.amount_input.setFocus()

    def _on_method_changed(self, method):
        is_cash = method == "CASH"

        if is_cash:
            self.amount_label.setText(
                f"Cash Received ({settings_store.currency_symbol})"
            )

            self.amount_input.setPlaceholderText(
                "Enter actual cash received"
            )

            self.quick_cash_widget.setVisible(True)
            self.change_card.setVisible(True)

            self.reference_input.setPlaceholderText(
                "Optional cash transaction note"
            )

            self.payment_hint.setText(
                "Enter the actual cash handed over by the "
                "customer. The system calculates the amount "
                "applied to the sale and any change due."
            )

        elif method == "MPESA":
            self.amount_label.setText(
                f"M-Pesa Amount Confirmed "
                f"({settings_store.currency_symbol})"
            )

            self.amount_input.setPlaceholderText(
                "Enter confirmed M-Pesa amount"
            )

            self.quick_cash_widget.setVisible(False)
            self.change_card.setVisible(False)

            self.reference_input.setPlaceholderText(
                "M-Pesa transaction code (optional)"
            )

            self.payment_hint.setText(
                "Enter the amount confirmed as received "
                "through M-Pesa. Do not enter an unconfirmed "
                "or merely promised payment."
            )

        else:
            self.amount_label.setText(
                f"Card Amount Confirmed "
                f"({settings_store.currency_symbol})"
            )

            self.amount_input.setPlaceholderText(
                "Enter confirmed card payment"
            )

            self.quick_cash_widget.setVisible(False)
            self.change_card.setVisible(False)

            self.reference_input.setPlaceholderText(
                "Card slip / approval code (optional)"
            )

            self.payment_hint.setText(
                "Enter the amount confirmed by the card "
                "terminal or payment processor."
            )

        # Never carry an amount from one payment method
        # into another.
        self.amount_input.clear()

        self.cash_tendered = None
        self.change_due = Decimal("0.00")

        self._update_payment_state()

    def _calculate_payment(self):
        entered = self._parse_amount(
            self.amount_input.text()
        )

        if entered is None or entered <= 0:
            return None, None, Decimal("0.00")

        entered = self._money(entered)

        if entered <= 0:
            return None, None, Decimal("0.00")

        if self.method_combo.currentText() == "CASH":
            applied = min(
                entered,
                self.balance,
            )

            change = max(
                entered - self.balance,
                Decimal("0.00"),
            )

            return (
                entered,
                self._money(applied),
                self._money(change),
            )

        if entered > self.balance:
            return entered, None, Decimal("0.00")

        return (
            entered,
            entered,
            Decimal("0.00"),
        )

    def _update_payment_state(self, _value=None):
        entered, applied, change = (
            self._calculate_payment()
        )

        if applied is None:
            self.pay_button.setText("Record Payment")

        elif applied >= self.balance:
            self.pay_button.setText(
                "Pay & Complete Sale"
            )

        else:
            self.pay_button.setText(
                "Record Partial Payment"
            )

        if self.method_combo.currentText() == "CASH":
            if entered is None or applied is None:
                self.change_value_label.setText(
                    format_currency(0)
                )
                self.change_value_label.setStyleSheet("")

            else:
                self.change_value_label.setText(
                    format_currency(change)
                )
                self.change_value_label.setStyleSheet(
                    "color: #15803D;"
                )

    def _validate_and_accept(self):
        entered, applied, change = (
            self._calculate_payment()
        )

        if entered is None or entered <= 0:
            Notification.warning(
                self,
                "Payment Required",
                "Enter the actual amount received or "
                "confirmed before recording this payment.",
            )
            self.amount_input.setFocus()
            return

        if applied is None:
            if self.method_combo.currentText() == "CASH":
                Notification.warning(
                    self,
                    "Invalid Cash Amount",
                    "The cash amount entered is invalid.",
                )
            else:
                Notification.warning(
                    self,
                    "Invalid Payment Amount",
                    "The payment cannot exceed the "
                    "outstanding balance.",
                )

            self.amount_input.setFocus()
            return

        if applied <= 0:
            Notification.warning(
                self,
                "Invalid Payment",
                "The payment must be greater than zero.",
            )
            self.amount_input.setFocus()
            return

        method = self.method_combo.currentText()

        if method == "CASH":
            self.cash_tendered = entered
            self.change_due = change

        else:
            self.cash_tendered = None
            self.change_due = Decimal("0.00")

        self.payment_payload = {
            "method": method,
            "amount_received": str(entered),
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

        self.set_sale_status("NO ACTIVE SALE", "idle")
        self.update_sale_controls()
        self.focus_search()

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
                border: 1px solid #BFDBFE;
                border-radius: 5px;
                padding: 0px;
                font-size: 13px;
                font-weight: 700;
            }
            QPushButton#cartQtyButton:hover {
                background-color: #DBEAFE;
            }
            QPushButton#cartQtyButton:disabled {
                background-color: #F8FAFC;
                color: #CBD5E1;
                border-color: #E2E8F0;
            }
            QLineEdit#cartQtyInput {
                background-color: #FFFFFF;
                color: #172033;
                border: 1px solid #CBD5E1;
                border-radius: 5px;
                padding: 0px 4px;
                font-size: 12px;
                font-weight: 700;
            }
            QLineEdit#cartQtyInput:focus {
                border: 1.5px solid #2563EB;
                background-color: #F8FAFC;
            }
            QPushButton#cartRemoveButton {
                background-color: #FEE2E2;
                color: #B91C1C;
                border: none;
                border-radius: 5px;
                padding: 2px 6px;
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

        if available_width >= 540:
            qty_width, price_width, total_width, actions_width = (
                116, 82, 92, 74
            )
            btn_size, input_min, gap = 24, 38, 3

        elif available_width >= 450:
            qty_width, price_width, total_width, actions_width = (
                104, 72, 82, 66
            )
            btn_size, input_min, gap = 22, 34, 2

        else:
            qty_width, price_width, total_width, actions_width = (
                96, 64, 72, 60
            )
            btn_size, input_min, gap = 20, 30, 2

        fixed_width = (
            qty_width + price_width + total_width + actions_width
        )
        product_width = available_width - fixed_width

        if product_width < 80:
            difference = 80 - product_width

            qty_reduction = min(difference, qty_width - 86)
            qty_width -= qty_reduction
            difference -= qty_reduction

            if difference > 0:
                total_reduction = min(
                    difference,
                    total_width - 62,
                )
                total_width -= total_reduction
                difference -= total_reduction

            if difference > 0:
                price_reduction = min(
                    difference,
                    price_width - 54,
                )
                price_width -= price_reduction

        self.cart_table.setColumnWidth(1, qty_width)
        self.cart_table.setColumnWidth(2, price_width)
        self.cart_table.setColumnWidth(3, total_width)
        self.cart_table.setColumnWidth(4, actions_width)

        self.cart_table.horizontalHeader().setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch,
        )

        for row in range(self.cart_table.rowCount()):
            stepper = self.cart_table.cellWidget(row, 1)

            if isinstance(stepper, QuantityStepperWidget):
                stepper.apply_compact_sizes(
                    btn_size,
                    input_min,
                    gap,
                )

            remove_widget = self.cart_table.cellWidget(row, 4)

            if remove_widget is not None:
                btn = remove_widget.findChild(QPushButton)

                if btn is not None:
                    btn.setFixedHeight(btn_size + 2)

    def _add_summary_row(
        self,
        layout,
        caption_text,
        caption_obj,
        value_obj,
    ):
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

        self.sale_label = QLabel("NO ACTIVE SALE")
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

        product_subtitle = QLabel(
            "Search by name or scan a barcode."
        )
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
        self.search_input.textChanged.connect(
            self.on_search_text_changed
        )
        self.search_input.search_triggered.connect(
            lambda _q: self.search_product(show_feedback=False)
        )

        self.search_button = QPushButton("Search")
        self.search_button.setObjectName("primaryButton")
        self.search_button.setMinimumHeight(42)
        self.search_button.setMinimumWidth(90)
        self.search_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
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
            [
                "IMAGE",
                "PRODUCT",
                "BARCODE",
                f"PRICE ({settings_store.currency_symbol.upper()})",
                "STOCK",
            ],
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
        self.product_results.setFocusPolicy(
            Qt.FocusPolicy.NoFocus
        )

        self.product_results.setMouseTracking(True)
        self.product_results.viewport().setMouseTracking(True)
        self.product_results.setSelectionBehavior(
            self.product_results.SelectionBehavior.SelectRows
        )
        self.product_results.setSelectionMode(
            self.product_results.SelectionMode.SingleSelection
        )

        self.product_delegate = AnimatedProductDelegate(
            self.product_results
        )
        self.product_results.setItemDelegate(
            self.product_delegate
        )

        self.product_results.cellEntered.connect(
            self.product_delegate.animate_to
        )
        self.product_results.viewport().installEventFilter(
            self.product_delegate
        )

        self.product_results.cellClicked.connect(
            self.add_product_from_row
        )

        self.products_empty = EmptyStateOverlay(
            self.product_results,
            title="Scan a barcode or search products",
            subtitle="Matching items will appear here for quick addition.",
        )
        self.products_empty.show_empty()

        left_layout.addWidget(self.product_results, 1)

        footer_hint = QLabel(
            "Tip: Click any product to add it to the current sale. "
            "Use − / + or type directly in QTY and press Enter."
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
            ["PRODUCT", "QTY", "PRICE", "TOTAL", "ACTION"],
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
            summary_layout,
            "Subtotal",
            "summaryCaption",
            "summaryValue",
        )
        self.total_label = self._add_summary_row(
            summary_layout,
            "TOTAL",
            "totalCaption",
            "totalValue",
        )

        separator = QFrame()
        separator.setObjectName("divider")
        separator.setFrameShape(QFrame.Shape.HLine)
        summary_layout.addWidget(separator)

        self.paid_label = self._add_summary_row(
            summary_layout,
            "Paid",
            "summaryCaption",
            "summaryValue",
        )
        self.balance_label = self._add_summary_row(
            summary_layout,
            "BALANCE DUE",
            "totalCaption",
            "balanceValue",
        )

        right_layout.addWidget(summary_frame)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self.void_button = QPushButton("Void / Clear")
        self.void_button.setObjectName("dangerSoftButton")
        self.void_button.setMinimumHeight(42)
        self.void_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.void_button.clicked.connect(self.void_current_sale)

        self.new_sale_button = QPushButton("New Sale")
        self.new_sale_button.setMinimumHeight(42)
        self.new_sale_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.new_sale_button.clicked.connect(self.start_new_sale)

        self.checkout_button = QPushButton("Complete Sale  (F9)")
        self.checkout_button.setObjectName("successButton")
        self.checkout_button.setMinimumHeight(42)
        self.checkout_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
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

        QTimer.singleShot(
            100,
            self.adjust_responsive_layout,
        )

    def setup_shortcuts(self):
        self.search_shortcut = QShortcut(
            QKeySequence("Ctrl+F"),
            self,
        )
        self.search_shortcut.activated.connect(self.focus_search)

        self.checkout_shortcut = QShortcut(
            QKeySequence("F9"),
            self,
        )
        self.checkout_shortcut.activated.connect(self.complete_sale)

        self.new_sale_shortcut = QShortcut(
            QKeySequence("Ctrl+N"),
            self,
        )
        self.new_sale_shortcut.activated.connect(self.start_new_sale)

    def focus_search(self):
        self.search_input.setFocus()
        self.search_input.selectAll()

    def update_sale_controls(self):
        active = self.sale_id is not None

        self.checkout_button.setEnabled(
            active
            and bool(self.cart)
            and not self.processing_checkout
        )

        self.void_button.setEnabled(
            active
            and bool(self.cart)
            and self.total_paid <= 0.009
            and not self.processing_product
            and not self.processing_checkout
        )

        self.new_sale_button.setEnabled(
            not active
            and not self.starting_sale
            and not self.processing_checkout
        )

        self.search_button.setEnabled(
            not self.processing_product
            and not self.processing_checkout
        )
        self.search_input.setEnabled(
            not self.processing_product
            and not self.processing_checkout
        )

        row_enabled = (
            active
            and not self.processing_product
            and not self.processing_checkout
        )

        for row in range(self.cart_table.rowCount()):
            stepper = self.cart_table.cellWidget(row, 1)

            if isinstance(stepper, QuantityStepperWidget):
                stepper.sync(
                    stepper._current_qty,
                    enabled=row_enabled,
                )

    def _apply_sale_data(self, data):
        if not isinstance(data, dict) or not data.get("id"):
            return

        self.sale_id = data["id"]
        self.sale_reference = data.get("reference", "")
        self.sale_data = data
        self.cart = data.get("items", [])
        self.payments = data.get("payments", [])

        self.set_sale_status(
            f"SALE: {self.sale_reference}",
            "active",
        )
        self.refresh_cart()

    def start_new_sale(self):
        """
        Prepare an empty POS screen locally.

        A database sale is created only when the first product is selected.
        """
        if self.sale_id is not None or self.starting_sale:
            return

        self.starting_sale = True

        try:
            self._last_cash_tendered = None
            self._last_change_due = None

            self.sale_id = None
            self.sale_reference = None
            self.sale_data = {}
            self.cart = []
            self.payments = []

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
            self.focus_search()

        finally:
            self.starting_sale = False
            self.update_sale_controls()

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

        if (
            not query
            or self.processing_product
            or self.processing_checkout
        ):
            return

        generation = self._search_guard.next()

        def on_success(result):
            if not self._search_guard.is_current(generation):
                return

            products = extract_results(result)

            rows = [
                [
                    make_table_item(
                        "No image",
                        align=Qt.AlignmentFlag.AlignCenter,
                    ),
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

            set_table_rows(
                self.product_results,
                rows,
                row_data=products,
            )

            for row, product in enumerate(products):
                self.product_results.setRowHeight(row, 80)

                image_url = (
                    product.get("image")
                    or product.get("image_url")
                )

                if image_url:
                    self.load_product_thumbnail(
                        image_url,
                        row,
                        generation,
                    )

            self.results_count_label.setText(
                f"{len(products)} products"
            )

            if products:
                self.products_empty.hide_overlay()
                self.product_results.selectRow(0)

                exact_barcode_product = next(
                    (
                        product
                        for product in products
                        if str(
                            product.get("barcode") or ""
                        ).strip() == query
                    ),
                    None,
                )

                if exact_barcode_product is not None:
                    self.add_product_from_data(
                        exact_barcode_product
                    )

            else:
                self.products_empty.show_empty(
                    title="No matching products",
                    subtitle=(
                        f'Nothing matched "{query}". '
                        "Try another name or barcode."
                    ),
                )

                if show_feedback:
                    Notification.information(
                        self,
                        "Product Search",
                        "No matching products found.",
                    )

        def on_error(err: APIError):
            if self._search_guard.is_current(generation):
                handle_api_error(
                    self,
                    "POS Error",
                    err,
                )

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
        if self.processing_product or self.processing_checkout:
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
            "on_error": lambda err: handle_api_error(
                self,
                "POS Error",
                err,
            ),
            "on_finished": on_finished,
        }

        if payload is not None:
            kwargs["json"] = payload

        request_fn(url, **kwargs)

    def add_product_from_data(self, product):
        if self.processing_product or self.processing_checkout:
            return

        barcode = str(product.get("barcode") or "").strip()

        if not barcode:
            Notification.warning(
                self,
                "Missing Barcode",
                "This product does not have a barcode.",
            )
            return

        if self.sale_id is None:
            self.processing_product = True
            self.update_sale_controls()

            def on_success(data):
                if not isinstance(data, dict) or not data.get("id"):
                    Notification.warning(
                        self,
                        "POS Error",
                        "The server did not return a valid sale.",
                    )
                    return

                self._apply_sale_data(data)
                self.search_input.clear()
                self.focus_search()

            def on_error(err: APIError):
                handle_api_error(
                    self,
                    "POS Error",
                    err,
                )

            def on_finished():
                self.processing_product = False
                self.update_sale_controls()

                if self.sale_id is not None:
                    self.search_input.setFocus()

            api_client.post(
                endpoints.POS_SALES,
                json={
                    "barcode": barcode,
                    "quantity": "1",
                },
                timeout=10,
                owner=self,
                on_success=on_success,
                on_error=on_error,
                on_finished=on_finished,
            )

            return

        self._mutate_cart(
            api_client.post,
            endpoints.pos_sale_items(self.sale_id),
            payload={
                "barcode": barcode,
                "quantity": "1",
            },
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
            handle_api_error(
                self,
                "POS Error",
                err,
            )

            if callable(on_complete):
                on_complete()

        api_client.get(
            endpoints.pos_sale_detail(self.sale_id),
            timeout=10,
            owner=self,
            on_success=on_success,
            on_error=on_error,
        )

    def set_quantity(self, item_id, qty_text):
        if self.sale_id is None or self.processing_product:
            return

        self._mutate_cart(
            api_client.patch,
            endpoints.pos_sale_item_detail(
                self.sale_id,
                item_id,
            ),
            payload={"quantity": str(qty_text)},
        )

    def change_quantity(self, item_id, current_quantity, change):
        new_quantity = float(current_quantity) + change

        if new_quantity <= 0:
            return

        qty_str = (
            str(int(new_quantity))
            if float(new_quantity).is_integer()
            else f"{new_quantity:g}"
        )

        self.set_quantity(item_id, qty_str)

    def remove_cart_item(self, item_id, product_name):
        if self.sale_id is None or self.processing_product:
            return

        answer = Notification.question(
            self,
            "Remove Product",
            f"Remove {product_name} from this sale?",
            buttons=(
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
            ),
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        self._mutate_cart(
            api_client.delete,
            endpoints.pos_sale_item_detail(
                self.sale_id,
                item_id,
            ),
        )

    def void_current_sale(self):
        if (
            self.sale_id is None
            or not self.cart
            or self.processing_product
        ):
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
            (
                f"Remove all {len(self.cart)} item(s) "
                f"from sale {self.sale_reference}?"
            ),
            buttons=(
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
            ),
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
                self.update_sale_controls()

        for item_id in item_ids:
            api_client.delete(
                endpoints.pos_sale_item_detail(
                    self.sale_id,
                    item_id,
                ),
                timeout=10,
                owner=self,
                on_success=lambda _d: _after_one(),
                on_error=lambda err: (
                    handle_api_error(
                        self,
                        "POS Error",
                        err,
                    ),
                    _after_one(),
                ),
            )

    def _create_cart_qty_cell(self, item_id, quantity):
        stepper = QuantityStepperWidget(
            quantity,
            parent=self.cart_table,
        )

        stepper.step_requested.connect(
            lambda delta, iid=item_id, qty=quantity:
            self.change_quantity(iid, qty, delta)
        )

        stepper.commit_requested.connect(
            lambda qty_text, iid=item_id:
            self.set_quantity(iid, qty_text)
        )

        return stepper

    def _create_cart_actions_cell(self, item_id, product_name):
        action_widget = QWidget()
        action_widget.setStyleSheet("background: transparent;")

        action_layout = QHBoxLayout(action_widget)
        action_layout.setContentsMargins(3, 2, 3, 2)
        action_layout.setSpacing(0)

        remove_button = QPushButton("Remove")
        remove_button.setObjectName("cartRemoveButton")
        remove_button.setToolTip("Remove product from sale")
        remove_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        remove_button.clicked.connect(
            lambda checked=False, iid=item_id, name=product_name:
            self.remove_cart_item(iid, name)
        )

        action_layout.addWidget(remove_button)
        return action_widget

    def refresh_cart(self):
        self.cart_table.clearContents()

        self.subtotal = float(
            self.sale_data.get("subtotal", 0)
        )
        self.total_amount = float(
            self.sale_data.get(
                "total_amount",
                self.subtotal,
            )
        )
        self.total_paid = float(
            self.sale_data.get("total_paid", 0)
        )
        self.balance = float(
            self.sale_data.get(
                "balance",
                max(self.total_amount - self.total_paid, 0),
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

            rows.append([
                name_item,
                make_table_item(""),
                make_table_item(
                    f"{unit_price:,.2f}",
                    align=RIGHT_ALIGN,
                ),
                make_table_item(
                    f"{line_total:,.2f}",
                    align=RIGHT_ALIGN,
                ),
                make_table_item(""),
            ])

            row_meta.append((
                item["id"],
                product_name,
                quantity,
            ))

        set_table_rows(
            self.cart_table,
            rows,
            row_data=self.cart,
        )

        row_enabled = (
            self.sale_id is not None
            and not self.processing_product
            and not self.processing_checkout
        )

        for row, (item_id, product_name, quantity) in enumerate(row_meta):
            stepper = self._create_cart_qty_cell(
                item_id,
                quantity,
            )
            stepper.sync(
                quantity,
                enabled=row_enabled,
            )

            self.cart_table.setCellWidget(
                row,
                1,
                stepper,
            )
            self.cart_table.setCellWidget(
                row,
                4,
                self._create_cart_actions_cell(
                    item_id,
                    product_name,
                ),
            )
            self.cart_table.setRowHeight(row, 54)

        self.cart_empty.set_visible_for_count(
            len(self.cart),
            title="Your cart is empty",
            subtitle="Scan a barcode or click a product on the left to begin.",
        )

        self.subtotal_label.setText(
            format_currency(self.subtotal)
        )
        self.total_label.setText(
            format_currency(self.total_amount)
        )
        self.paid_label.setText(
            format_currency(self.total_paid)
        )
        self.balance_label.setText(
            format_currency(self.balance)
        )
        self.cart_count_label.setText(
            f"{item_count:g} items"
        )

        self.update_sale_controls()

        QTimer.singleShot(
            0,
            self.adjust_responsive_layout,
        )

    def complete_sale(self):
        if self.sale_id is None:
            Notification.warning(
                self,
                "Checkout",
                "There is no active sale.",
            )
            return

        if not self.cart:
            Notification.warning(
                self,
                "Checkout",
                "Add products before completing the sale.",
            )
            return

        if self.processing_checkout:
            return

        if self.balance <= 0:
            self.finalize_sale()
            return

        self.open_checkout_dialog()

    def open_checkout_dialog(self):
        """
        Record payments continuously until the outstanding balance
        is fully settled.

        Partial payments:
        - Are saved immediately.
        - Refresh the sale and its outstanding balance.
        - Automatically reopen checkout.
        - Do not generate receipts or success notifications.

        Final payment:
        - Completes the sale.
        - Generates one final receipt.
        """

        if self.sale_id is None:
            self._finish_checkout()
            return

        if self.processing_checkout:
            return

        if self.balance <= 0.009:
            self.finalize_sale()
            return

        dialog = CheckoutDialog(
            self.sale_reference,
            self.balance,
            parent=self,
        )

        if (
            dialog.exec() != QDialog.DialogCode.Accepted
            or not dialog.payment_payload
        ):
            # Cancellation leaves the sale open with all
            # previously recorded partial payments intact.
            self._finish_checkout()
            return

        if dialog.payment_payload.get("method") == "CASH":
            self._last_cash_tendered = dialog.cash_tendered
            self._last_change_due = dialog.change_due
        else:
            self._last_cash_tendered = None
            self._last_change_due = None

        sale_id = self.sale_id

        self.processing_checkout = True
        self.update_sale_controls()

        def on_payment_success(_data):

            def after_reload():
                if self.balance <= 0.009:
                    self.finalize_sale()
                    return

                # The payment was partial.
                # Release the checkout lock before reopening
                # the dialog so the cashier can enter the next
                # payment immediately.
                self._finish_checkout()

                QTimer.singleShot(
                    150,
                    self.open_checkout_dialog,
                )

            self.load_sale(
                on_complete=after_reload
            )

        def on_payment_error(err: APIError):
            handle_api_error(
                self,
                "POS Error",
                err,
            )

            self.load_sale(
                on_complete=self._finish_checkout
            )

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

        if self.processing_checkout is False:
            self.processing_checkout = True
            self.update_sale_controls()

        sale_id = self.sale_id
        completed_reference = self.sale_reference

        completed_sale = dict(self.sale_data)
        completed_sale.setdefault(
            "items",
            list(self.cart),
        )
        completed_sale.setdefault(
            "payments",
            list(self.payments),
        )
        completed_sale.setdefault(
            "cashier_name",
            self.username,
        )

        tendered = self._last_cash_tendered
        change_due = self._last_change_due

        def on_success(response_data):
            if isinstance(response_data, dict):
                completed_sale.update(response_data)
                completed_sale.setdefault(
                    "items",
                    list(self.cart),
                )
                completed_sale.setdefault(
                    "payments",
                    list(self.payments),
                )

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

            self.set_sale_status(
                "NO ACTIVE SALE",
                "idle",
            )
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
            on_error=lambda err: handle_api_error(
                self,
                "POS Error",
                err,
            ),
            on_finished=self._finish_checkout,
        )