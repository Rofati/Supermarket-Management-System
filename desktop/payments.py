
import math

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QTextDocument,
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QDateEdit,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QSizePolicy,
)

import endpoints
from api_client import APIError, api_client
from async_helpers import (
    BatchTracker,
    BusyLock,
    RequestGuard,
    handle_api_error,
)
from formatters import (
    extract_results,
    format_currency,
    format_qty,
    format_timestamp,
)
from notifications import Notification
from settings_store import settings_store
from ui_widgets import (
    AnimatedComboBox,
    DebouncedSearchBar,
    EmptyStateOverlay,
    create_stat_card,
    create_table,
    get_selected_row_data,
    make_table_item,
    set_table_rows,
)


LEFT_ALIGN = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
RIGHT_ALIGN = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
CENTER_ALIGN = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignCenter

DEFAULT_PAGE_SIZE = 25

NAVY = "#14243D"
NAVY_HOVER = "#1E3A5F"
BLUE = "#2563EB"
BORDER = "#CBD5E1"
TEXT = "#172033"
MUTED = "#64748B"

METHOD_LABELS = {
    "CASH": ("Cash", "#059669"),
    "MPESA": ("M-PESA", "#0284C7"),
    "CARD": ("Card", "#7C3AED"),
}

STATUS_LABELS = {
    "COMPLETED": ("Completed", "#059669"),
    "OPEN": ("Open", "#D97706"),
    "VOID": ("Voided", "#DC2626"),
}


# ============================================================
# DROPDOWN ICONS
# ============================================================

def create_filter_icon(icon_type):
    """Generate a clean blue icon for the right side of a dropdown."""

    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    pen = QPen(QColor("#2563EB"))
    pen.setWidthF(1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)

    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if icon_type == "payment":
        painter.drawRoundedRect(2.5, 5, 19, 14, 3, 3)
        painter.drawLine(4, 10, 20, 10)
        painter.drawLine(5, 15, 10, 15)

    elif icon_type == "status":
        painter.drawEllipse(3, 3, 18, 18)
        painter.drawLine(7.5, 12, 10.5, 15)
        painter.drawLine(10.5, 15, 16.5, 8.5)

    painter.end()

    return QIcon(pixmap)


# ============================================================
# CALENDAR DATE EDIT
# ============================================================

class CalendarIconDateEdit(QDateEdit):
    """Modern date editor with a custom calendar icon on the right."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setCalendarPopup(True)
        self.setDisplayFormat("dd MMM yyyy")
        self.setMinimumHeight(38)
        self.setMinimumWidth(135)

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.setStyleSheet("""
            QDateEdit {
                background-color: #F8FAFC;
                color: #172033;
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 7px 36px 7px 9px;
                font-size: 12px;
                font-weight: 500;
                min-height: 20px;
                selection-background-color: #DBEAFE;
                selection-color: #172033;
            }

            QDateEdit:hover {
                border: 1px solid #93C5FD;
                background-color: #FFFFFF;
            }

            QDateEdit:focus {
                border: 1px solid #2563EB;
                background-color: #FFFFFF;
            }

            QDateEdit::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: right center;
                width: 31px;
                border-left: 1px solid #E2E8F0;
                background-color: #F1F5F9;
                border-top-right-radius: 6px;
                border-bottom-right-radius: 6px;
            }

            QDateEdit::drop-down:hover {
                background-color: #DBEAFE;
            }

            QDateEdit::down-arrow {
                image: none;
                width: 0px;
                height: 0px;
            }
        """)

        self.calendarWidget().setStyleSheet("""
            QWidget {
                background-color: #FFFFFF;
                color: #172033;
            }

            QToolButton {
                background-color: #14243D;
                color: #FFFFFF;
                border-radius: 4px;
                padding: 5px;
                font-weight: 600;
            }

            QToolButton:hover {
                background-color: #1E3A5F;
            }

            QCalendarWidget QAbstractItemView {
                background-color: #FFFFFF;
                color: #172033;
                selection-background-color: #2563EB;
                selection-color: #FFFFFF;
                outline: none;
            }

            QCalendarWidget QAbstractItemView:disabled {
                color: #CBD5E1;
            }
        """)

    def paintEvent(self, event):
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        icon_size = 17
        icon_x = self.width() - 23
        icon_y = (self.height() - icon_size) / 2

        painter.setPen(
            QPen(
                QColor("#2563EB"),
                1.6,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )

        painter.setBrush(Qt.BrushStyle.NoBrush)

        painter.drawRoundedRect(
            int(icon_x - 7),
            int(icon_y),
            17,
            16,
            2,
            2,
        )

        painter.drawLine(
            int(icon_x - 7),
            int(icon_y + 5),
            int(icon_x + 10),
            int(icon_y + 5),
        )

        painter.drawLine(
            int(icon_x - 3),
            int(icon_y - 2),
            int(icon_x - 3),
            int(icon_y + 3),
        )

        painter.drawLine(
            int(icon_x + 5),
            int(icon_y - 2),
            int(icon_x + 5),
            int(icon_y + 3),
        )

        painter.setBrush(QColor("#2563EB"))
        painter.setPen(Qt.PenStyle.NoPen)

        for x in (icon_x - 3, icon_x + 2):
            for y in (icon_y + 8, icon_y + 12):
                painter.drawEllipse(int(x), int(y), 2, 2)

        painter.end()


# ============================================================
# TABLE CONFIGURATION
# ============================================================

def configure_payments_table(table, widths=None, stretch_column=None):
    """Shared professional table appearance."""

    header = table.horizontalHeader()

    header.setDefaultAlignment(LEFT_ALIGN)
    header.setSectionResizeMode(
        QHeaderView.ResizeMode.Interactive
    )
    header.setMinimumSectionSize(70)
    header.setStretchLastSection(False)

    if widths:
        for column, width in enumerate(widths):
            table.setColumnWidth(column, width)

    if stretch_column is not None:
        header.setSectionResizeMode(
            stretch_column,
            QHeaderView.ResizeMode.Stretch,
        )

    header.setStyleSheet("""
        QHeaderView::section {
            background-color: #14243D;
            color: #FFFFFF;
            padding: 11px 8px;
            border: none;
            border-right: 1px solid #263B59;
            border-bottom: 2px solid #2563EB;
            font-size: 12px;
            font-weight: 600;
        }
        QHeaderView::section:hover {
            background-color: #1E3A5F;
        }
    """)

    table.setAlternatingRowColors(True)
    table.setWordWrap(False)
    table.setHorizontalScrollMode(
        table.ScrollMode.ScrollPerPixel
    )
    table.setTextElideMode(Qt.TextElideMode.ElideRight)

    table.setStyleSheet("""
        QTableWidget {
            background-color: #FFFFFF;
            alternate-background-color: #F8FAFC;
            gridline-color: #E2E8F0;
            color: #172033;
            selection-background-color: #DBEAFE;
            selection-color: #172033;
        }
        QTableWidget::item {
            padding: 5px 8px;
            border-bottom: 1px solid #E2E8F0;
        }
        QTableWidget::item:selected {
            background-color: #DBEAFE;
            color: #172033;
        }
        QTableCornerButton::section {
            background-color: #14243D;
            border: none;
        }
    """)


# ============================================================
# TABLE PAGINATION
# ============================================================

class _TablePaginationBar(QFrame):
    """DRF-compatible pagination footer."""

    page_changed = Signal(int)

    def __init__(self, page_size=DEFAULT_PAGE_SIZE, parent=None):
        super().__init__(parent)

        self.page_size = page_size
        self.current_page = 1
        self.total_pages = 1
        self.total_count = 0

        self.setObjectName("paginationBar")
        self.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True
        )

        self.setStyleSheet("""
            QFrame#paginationBar {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
            }
            QLabel#paginationInfo {
                background-color: transparent;
                border: none;
                color: #64748B;
                font-size: 12px;
                font-weight: 500;
            }
            QPushButton#paginationButton {
                background-color: #F8FAFC;
                color: #172033;
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton#paginationButton:hover:enabled {
                background-color: #EFF6FF;
                color: #2563EB;
                border-color: #93C5FD;
            }
            QPushButton#paginationButton:disabled {
                background-color: #F8FAFC;
                color: #94A3B8;
                border-color: #E2E8F0;
            }
        """)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(8)

        self.info_label = QLabel("Showing 0 items")
        self.info_label.setObjectName("paginationInfo")

        self.prev_button = QPushButton("Previous")
        self.prev_button.setObjectName("paginationButton")
        self.prev_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.prev_button.clicked.connect(self._go_prev)

        self.page_label = QLabel("Page 1 of 1")
        self.page_label.setObjectName("paginationInfo")

        self.next_button = QPushButton("Next")
        self.next_button.setObjectName("paginationButton")
        self.next_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.next_button.clicked.connect(self._go_next)

        layout.addWidget(self.info_label)
        layout.addStretch()
        layout.addWidget(self.prev_button)
        layout.addWidget(self.page_label)
        layout.addWidget(self.next_button)

        self.setVisible(False)

    def update_from_response(self, data, current_page, item_count):
        self.current_page = max(1, int(current_page))

        if isinstance(data, dict) and "count" in data:
            total = int(data.get("count") or 0)
            has_next = bool(data.get("next"))
            has_prev = bool(data.get("previous"))

            effective_size = self.page_size

            if has_next and item_count > 0:
                effective_size = item_count

            total_pages = (
                max(1, math.ceil(total / effective_size))
                if total > 0 else 1
            )
        else:
            total = item_count
            has_next = False
            has_prev = False
            effective_size = max(item_count, 1)
            total_pages = 1

        self.total_count = total
        self.total_pages = total_pages

        if total == 0:
            self.info_label.setText("Showing 0 items")
            self.page_label.setText("Page 1 of 1")
            self.prev_button.setEnabled(False)
            self.next_button.setEnabled(False)
            self.setVisible(False)
            return

        start = (
            (self.current_page - 1) * effective_size + 1
        )
        end = min(start + item_count - 1, total)

        self.info_label.setText(
            f"Showing {start}–{end} of {total}"
        )

        self.page_label.setText(
            f"Page {self.current_page} of {total_pages}"
        )

        self.prev_button.setEnabled(
            has_prev and self.current_page > 1
        )
        self.next_button.setEnabled(
            has_next and self.current_page < total_pages
        )

        self.setVisible(True)

    def _go_prev(self):
        if self.current_page > 1:
            self.page_changed.emit(self.current_page - 1)

    def _go_next(self):
        if self.current_page < self.total_pages:
            self.page_changed.emit(self.current_page + 1)


# ============================================================
# SALE DETAILS AND RECEIPT DIALOG
# ============================================================

class SaleDetailDialog(QDialog):
    """Sale details, payment breakdown, receipt printing and voiding."""

    sale_voided = Signal()

    def __init__(self, sale_id, can_void_completed=False, parent=None):
        super().__init__(parent)

        self.sale_id = sale_id
        self.can_void_completed = can_void_completed
        self.sale_data = None
        self._void_lock = BusyLock()

        self.setWindowTitle("Sale & Receipt Details")
        self.setMinimumSize(720, 560)
        self.resize(760, 620)

        self.setStyleSheet("""
            QDialog {
                background-color: #F1F5F9;
            }
            QFrame#detailCard {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 10px;
            }
            QFrame#detailCard QLabel {
                background-color: transparent;
                border: none;
            }
            QLabel#metaKey {
                color: #64748B;
                font-size: 11px;
                font-weight: 700;
            }
            QLabel#metaValue {
                color: #0F172A;
                font-size: 13px;
                font-weight: 600;
            }
            QLabel#totalLabel {
                color: #0F172A;
                font-size: 15px;
                font-weight: 700;
            }
        """)

        self._build_ui()
        self._load_sale()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        meta_card = QFrame()
        meta_card.setObjectName("detailCard")
        meta_card.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True
        )

        meta_grid = QGridLayout(meta_card)
        meta_grid.setContentsMargins(14, 12, 14, 12)
        meta_grid.setHorizontalSpacing(20)
        meta_grid.setVerticalSpacing(4)

        self.lbl_ref = self._add_meta_field(
            meta_grid, 0, 0, "RECEIPT / REF"
        )
        self.lbl_status = self._add_meta_field(
            meta_grid, 0, 1, "STATUS"
        )
        self.lbl_cashier = self._add_meta_field(
            meta_grid, 0, 2, "CASHIER"
        )
        self.lbl_date = self._add_meta_field(
            meta_grid, 0, 3, "DATE & TIME"
        )

        root.addWidget(meta_card)

        items_card = QFrame()
        items_card.setObjectName("detailCard")
        items_card.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True
        )

        items_layout = QVBoxLayout(items_card)
        items_layout.setContentsMargins(12, 10, 12, 12)
        items_layout.setSpacing(6)

        items_title = QLabel("Items Sold")
        items_title.setObjectName("sectionTitle")
        items_layout.addWidget(items_title)

        self.items_table = create_table(
            [
                "Product",
                "Barcode",
                "Qty",
                "Unit Price",
                "Line Total",
            ],
            row_height=38,
        )

        configure_payments_table(
            self.items_table,
            widths=[230, 125, 75, 125, 125],
            stretch_column=0,
        )

        items_layout.addWidget(self.items_table, 1)
        root.addWidget(items_card, 3)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(12)

        pay_card = QFrame()
        pay_card.setObjectName("detailCard")
        pay_card.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True
        )

        pay_layout = QVBoxLayout(pay_card)
        pay_layout.setContentsMargins(12, 10, 12, 12)
        pay_layout.setSpacing(6)

        pay_title = QLabel("Payment Breakdown")
        pay_title.setObjectName("sectionTitle")
        pay_layout.addWidget(pay_title)

        self.payments_table = create_table(
            ["Method", "Amount", "Reference", "Time"],
            row_height=34,
        )

        configure_payments_table(
            self.payments_table,
            widths=[100, 125, 150, 135],
            stretch_column=2,
        )

        pay_layout.addWidget(self.payments_table, 1)
        bottom_row.addWidget(pay_card, 3)

        totals_card = QFrame()
        totals_card.setObjectName("detailCard")
        totals_card.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground, True
        )

        totals_layout = QGridLayout(totals_card)
        totals_layout.setContentsMargins(14, 12, 14, 12)
        totals_layout.setVerticalSpacing(8)

        self.lbl_subtotal = self._add_total_row(
            totals_layout, 0, "Subtotal"
        )
        self.lbl_discount = self._add_total_row(
            totals_layout, 1, "Discount"
        )
        self.lbl_total = self._add_total_row(
            totals_layout, 2, "Total", emphasize=True
        )
        self.lbl_paid = self._add_total_row(
            totals_layout, 3, "Paid"
        )
        self.lbl_balance = self._add_total_row(
            totals_layout, 4, "Balance"
        )

        bottom_row.addWidget(totals_card, 2)
        root.addLayout(bottom_row, 2)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.btn_void = QPushButton("Void Sale")
        self.btn_void.setObjectName("dangerButton")
        self.btn_void.setMinimumHeight(40)
        self.btn_void.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.btn_void.setEnabled(False)
        self.btn_void.clicked.connect(self._confirm_void)

        self.btn_print = QPushButton("Print Receipt")
        self.btn_print.setObjectName("primaryButton")
        self.btn_print.setMinimumHeight(40)
        self.btn_print.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.btn_print.setEnabled(False)
        self.btn_print.clicked.connect(self._print_receipt)

        btn_close = QPushButton("Close")
        btn_close.setObjectName("secondaryActionButton")
        btn_close.setMinimumHeight(40)
        btn_close.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        btn_close.clicked.connect(self.accept)

        btn_row.addWidget(self.btn_void)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_print)
        btn_row.addWidget(btn_close)

        root.addLayout(btn_row)

    def _add_meta_field(self, grid, row, col, label_text):
        key_lbl = QLabel(label_text)
        key_lbl.setObjectName("metaKey")

        val_lbl = QLabel("Loading...")
        val_lbl.setObjectName("metaValue")

        grid.addWidget(key_lbl, row * 2, col)
        grid.addWidget(val_lbl, row * 2 + 1, col)

        return val_lbl

    def _add_total_row(self, grid, row, title, emphasize=False):
        key_label = QLabel(title)
        key_label.setObjectName(
            "totalLabel" if emphasize else "metaKey"
        )

        value_label = QLabel(format_currency(0))
        value_label.setObjectName(
            "totalLabel" if emphasize else "metaValue"
        )
        value_label.setAlignment(RIGHT_ALIGN)

        grid.addWidget(key_label, row, 0)
        grid.addWidget(value_label, row, 1)

        return value_label

    def _load_sale(self):
        api_client.get(
            endpoints.pos_sale_receipt(self.sale_id),
            timeout=15,
            owner=self,
            on_success=self._populate_sale,
            on_error=lambda err: handle_api_error(
                self,
                "Sale Details",
                err,
                prefix="Unable to load sale details",
            ),
        )

    def _populate_sale(self, data):
        if not isinstance(data, dict):
            return

        self.sale_data = data

        ref = data.get("reference") or f"#{self.sale_id}"
        raw_status = (data.get("status") or "").upper()

        status_text, status_color = STATUS_LABELS.get(
            raw_status,
            (raw_status, "#334155"),
        )

        self.setWindowTitle(f"Sale Details — {ref}")

        self.lbl_ref.setText(ref)
        self.lbl_status.setText(status_text)

        self.lbl_status.setStyleSheet(
            f"color: {status_color}; "
            "font-size: 13px; font-weight: 700;"
        )

        self.lbl_cashier.setText(data.get("cashier") or "-")
        self.lbl_date.setText(
            format_timestamp(data.get("created_at"))
        )

        item_rows = []

        for item in data.get("items") or []:
            item_rows.append([
                make_table_item(
                    item.get("product_name") or item.get("name") or "-",
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    item.get("barcode") or "-",
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    format_qty(item.get("quantity", 0)),
                    align=RIGHT_ALIGN,
                ),
                make_table_item(
                    format_currency(item.get("unit_price", 0)),
                    align=RIGHT_ALIGN,
                ),
                make_table_item(
                    format_currency(item.get("line_total", 0)),
                    align=RIGHT_ALIGN,
                ),
            ])

        set_table_rows(
            self.items_table,
            item_rows,
            alignments=[
                LEFT_ALIGN,
                LEFT_ALIGN,
                RIGHT_ALIGN,
                RIGHT_ALIGN,
                RIGHT_ALIGN,
            ],
        )

        pay_rows = []

        for payment in data.get("payments") or []:
            method_key = (
                payment.get("method") or ""
            ).upper()

            method_text, method_color = METHOD_LABELS.get(
                method_key,
                (method_key or "-", "#334155"),
            )

            pay_rows.append([
                make_table_item(
                    method_text,
                    align=LEFT_ALIGN,
                    color=method_color,
                ),
                make_table_item(
                    format_currency(payment.get("amount", 0)),
                    align=RIGHT_ALIGN,
                ),
                make_table_item(
                    payment.get("reference") or "-",
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    format_timestamp(payment.get("created_at")),
                    align=LEFT_ALIGN,
                ),
            ])

        set_table_rows(
            self.payments_table,
            pay_rows,
            alignments=[
                LEFT_ALIGN,
                RIGHT_ALIGN,
                LEFT_ALIGN,
                LEFT_ALIGN,
            ],
        )

        self.lbl_subtotal.setText(
            format_currency(data.get("subtotal", 0))
        )
        self.lbl_discount.setText(
            format_currency(data.get("discount", 0))
        )
        self.lbl_total.setText(
            format_currency(data.get("total_amount", 0))
        )
        self.lbl_paid.setText(
            format_currency(data.get("total_paid", 0))
        )
        self.lbl_balance.setText(
            format_currency(data.get("balance", 0))
        )

        self.btn_print.setEnabled(True)

        can_void = (
            raw_status == "OPEN"
            or (
                raw_status == "COMPLETED"
                and self.can_void_completed
            )
        )

        self.btn_void.setVisible(raw_status != "VOID")
        self.btn_void.setEnabled(can_void)

        if (
            raw_status == "COMPLETED"
            and not self.can_void_completed
        ):
            self.btn_void.setToolTip(
                "Only managers or administrators can void completed sales."
            )

    def _confirm_void(self):
        if not self.sale_data or self._void_lock.is_busy:
            return

        ref = self.sale_data.get(
            "reference",
            f"#{self.sale_id}",
        )

        raw_status = (
            self.sale_data.get("status") or ""
        ).upper()

        extra = (
            "\n\nStock quantities for all items in this sale will be restored."
            if raw_status == "COMPLETED"
            else ""
        )

        reason, ok = QInputDialog.getText(
            self,
            "Void Sale",
            f"Enter reason for voiding {ref}:{extra}",
        )

        if not ok:
            return

        reason = reason.strip()

        if not reason:
            Notification.warning(
                self,
                "Void Sale",
                "Please provide a reason for voiding this sale.",
            )
            return

        confirm = Notification.question(
            self,
            "Confirm Void Sale",
            f"Are you sure you want to void {ref}?{extra}",
            (
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
            ),
            QMessageBox.StandardButton.No,
        )

        if confirm != QMessageBox.StandardButton.Yes:
            return

        if not self._void_lock.start(
            button=self.btn_void,
            busy_text="Voiding...",
        ):
            return

        api_client.post(
            endpoints.pos_sale_void(self.sale_id),
            json={"reason": reason},
            timeout=15,
            owner=self,
            on_success=self._on_void_success,
            on_error=lambda err: handle_api_error(
                self,
                "Void Failed",
                err,
                prefix="Unable to void sale",
            ),
            on_finished=self._void_lock.finish,
        )

    def _on_void_success(self, updated_sale):
        Notification.success(
            self,
            "Sale voided successfully.",
            title="Payments",
        )

        self._populate_sale(updated_sale)
        self.sale_voided.emit()

    def _build_receipt_text(self):
        data = self.sale_data or {}

        store_name = (
            getattr(settings_store, "store_name", "")
            or "RA Supermarket"
        ).strip()

        store_phone = (
            getattr(settings_store, "store_phone", "") or ""
        ).strip()

        store_address = (
            getattr(settings_store, "store_address", "") or ""
        ).strip()

        footer = (
            getattr(settings_store, "receipt_footer", "")
            or "Thank you for shopping with us!"
        ).strip()

        lines = [store_name.upper()]

        if store_address:
            lines.append(store_address)

        if store_phone:
            lines.append(f"Tel: {store_phone}")

        lines.extend([
            "-" * 38,
            f"Receipt: {data.get('reference', '-')}",
            f"Date:    {format_timestamp(data.get('created_at'))}",
            f"Cashier: {data.get('cashier') or '-'}",
            f"Status:  {data.get('status') or '-'}",
            "-" * 38,
        ])

        for item in data.get("items") or []:
            name = (
                item.get("product_name")
                or item.get("name")
                or ""
            )

            quantity = format_qty(item.get("quantity", 0))
            unit_price = format_currency(item.get("unit_price", 0))
            line_total = format_currency(item.get("line_total", 0))

            lines.append(name[:38])
            lines.append(
                f"  {quantity} x {unit_price} = {line_total}"
            )

        lines.extend([
            "-" * 38,
            f"Subtotal: {format_currency(data.get('subtotal', 0))}",
            f"Discount: {format_currency(data.get('discount', 0))}",
            f"TOTAL:    {format_currency(data.get('total_amount', 0))}",
            f"Paid:     {format_currency(data.get('total_paid', 0))}",
            f"Balance:  {format_currency(data.get('balance', 0))}",
            "-" * 38,
            "Payments:",
        ])

        for payment in data.get("payments") or []:
            ref_part = (
                f" ({payment['reference']})"
                if payment.get("reference")
                else ""
            )

            lines.append(
                f"  {payment.get('method', '')}: "
                f"{format_currency(payment.get('amount', 0))}"
                f"{ref_part}"
            )

        lines.extend([
            "-" * 38,
            footer,
        ])

        return "\n".join(lines)

    def _print_receipt(self):
        if not self.sale_data:
            return

        printer = QPrinter(
            QPrinter.PrinterMode.HighResolution
        )

        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle("Print Receipt")

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        doc = QTextDocument()
        doc.setDefaultFont(QFont("Consolas", 9))
        doc.setPlainText(self._build_receipt_text())
        doc.print_(printer)


# ============================================================
# PAYMENTS PAGE
# ============================================================

class PaymentsPage(QWidget):

    def __init__(
        self,
        token=None,
        username="User",
        user_data=None,
        parent=None,
    ):
        super().__init__(parent)

        self.token = token
        self.username = username

        self.user_data = (
            user_data
            if isinstance(user_data, dict)
            else {}
        )

        self._is_manager = bool(
            self.user_data.get("is_staff")
            or self.user_data.get("is_superuser")
            or getattr(api_client, "is_staff", False)
            or getattr(api_client, "is_superuser", False)
        )

        self.payments = []
        self.sales = []

        self._payments_page = 1
        self._sales_page = 1

        self._payments_guard = RequestGuard()
        self._sales_guard = RequestGuard()

        self.setObjectName("pageRoot")

        self.init_ui()

        self._batch = BatchTracker(
            button=self.refresh_button,
            idle_text="Refresh Payments",
            busy_text="Loading...",
        )

        self.load_all()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 10, 0, 0)
        main_layout.setSpacing(14)

        action_bar = QHBoxLayout()

        hint = QLabel(
            "Track customer payments by method, inspect sales receipts, and manage voids."
        )
        hint.setObjectName("muted")

        self.refresh_button = QPushButton("Refresh Payments")
        self.refresh_button.setObjectName("primaryButton")
        self.refresh_button.setMinimumHeight(40)
        self.refresh_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.refresh_button.clicked.connect(self.load_all)

        action_bar.addWidget(hint)
        action_bar.addStretch()
        action_bar.addWidget(self.refresh_button)

        main_layout.addLayout(action_bar)

        summary_layout = QGridLayout()
        summary_layout.setSpacing(12)

        cards = [
            (
                "total_collected_value",
                "TOTAL COLLECTED",
                format_currency(0),
                "#2563EB",
                None,
            ),
            (
                "cash_total_value",
                "CASH",
                format_currency(0),
                "#059669",
                "CASH",
            ),
            (
                "mpesa_total_value",
                "M-PESA",
                format_currency(0),
                "#0284C7",
                "MPESA",
            ),
            (
                "card_total_value",
                "CARD",
                format_currency(0),
                "#7C3AED",
                "CARD",
            ),
        ]

        for col, (
            attr,
            heading,
            initial,
            accent,
            method_filter,
        ) in enumerate(cards):

            card, value_label = create_stat_card(
                title=heading,
                value=initial,
                accent_color=accent,
                clickable=True,
                on_click=lambda m=method_filter: self._filter_by_method(
                    m or ""
                ),
            )

            card.setAttribute(
                Qt.WidgetAttribute.WA_StyledBackground,
                True,
            )

            card_name = card.objectName() or "statCard"
            card.setObjectName(card_name)

            card.setStyleSheet(
                f"QFrame#{card_name} {{"
                "  background-color: #FFFFFF;"
                "  border: 1px solid #CBD5E1;"
                "  border-radius: 10px;"
                "}"
                f"QFrame#{card_name}:hover {{"
                "  border: 1px solid #3B82F6;"
                "  background-color: #F8FAFC;"
                "}"
                "QLabel {"
                "  background-color: transparent;"
                "  border: none;"
                "}"
            )

            setattr(self, attr, value_label)
            summary_layout.addWidget(card, 0, col)

        main_layout.addLayout(summary_layout)

        self.tabs = QTabWidget()

        self.tabs.addTab(
            self._create_payments_tab(),
            "Payments Ledger",
        )

        self.tabs.addTab(
            self._create_sales_tab(),
            "Sales History",
        )

        main_layout.addWidget(self.tabs, 1)

    def _style_card(self, frame, name):
        frame.setObjectName(name)

        frame.setAttribute(
            Qt.WidgetAttribute.WA_StyledBackground,
            True,
        )

        frame.setStyleSheet(
            f"QFrame#{name} {{"
            "  background-color: #FFFFFF;"
            "  border: 1px solid #CBD5E1;"
            "  border-radius: 10px;"
            "}"
            f"QFrame#{name} QLabel {{"
            "  background-color: transparent;"
            "  border: none;"
            "}"
            "QLabel#filterFieldLabel {"
            "  color: #64748B;"
            "  font-size: 10px;"
            "  font-weight: 700;"
            "  background: transparent;"
            "  border: none;"
            "}"
            "QDateEdit {"
            "  background-color: #F8FAFC;"
            "  color: #172033;"
            "  border: 1px solid #CBD5E1;"
            "  border-radius: 7px;"
            "  padding: 7px 36px 7px 9px;"
            "  font-size: 12px;"
            "  min-height: 20px;"
            "}"
            "QDateEdit:hover {"
            "  border: 1px solid #93C5FD;"
            "  background-color: #FFFFFF;"
            "}"
            "QDateEdit:focus {"
            "  border: 1px solid #2563EB;"
            "  background-color: #FFFFFF;"
            "}"
            "QDateEdit::drop-down {"
            "  subcontrol-origin: padding;"
            "  subcontrol-position: right center;"
            "  width: 31px;"
            "  border-left: 1px solid #E2E8F0;"
            "}"
            "QPushButton#todayFilterButton {"
            "  background-color: #EFF6FF;"
            "  color: #1D4ED8;"
            "  border: 1px solid #BFDBFE;"
            "  border-radius: 7px;"
            "  padding: 5px 9px;"
            "  font-size: 11px;"
            "  font-weight: 600;"
            "}"
            "QPushButton#todayFilterButton:hover {"
            "  background-color: #DBEAFE;"
            "  border: 1px solid #93C5FD;"
            "}"
            "QPushButton#todayFilterButton:pressed {"
            "  background-color: #BFDBFE;"
            "}"
            "QPushButton#receiptButton {"
            "  background-color: #14243D;"
            "  color: #FFFFFF;"
            "  border: 1px solid #14243D;"
            "  border-radius: 7px;"
            "  padding: 5px 9px;"
            "  font-size: 11px;"
            "  font-weight: 600;"
            "}"
            "QPushButton#receiptButton:hover {"
            "  background-color: #1E3A5F;"
            "  border-color: #1E3A5F;"
            "}"
            "QPushButton#receiptButton:pressed {"
            "  background-color: #0F172A;"
            "}"
        )

    def _create_filter_field(self, title, widget, width=None):
        container = QWidget()

        container.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        if width:
            container.setMinimumWidth(width)

        field_layout = QVBoxLayout(container)
        field_layout.setContentsMargins(0, 0, 0, 0)
        field_layout.setSpacing(5)

        label = QLabel(title.upper())
        label.setObjectName("filterFieldLabel")

        widget.setMinimumHeight(38)
        widget.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        field_layout.addWidget(label)
        field_layout.addWidget(widget)

        return container

    def _create_date_edit(self, default_date):
        edit = CalendarIconDateEdit()
        edit.setDate(default_date)
        return edit

    def _style_filter_button(self, button, object_name):
        button.setObjectName(object_name)
        button.setFixedHeight(38)
        button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )

    # --------------------------------------------------------
    # RESPONSIVE FILTER LAYOUT
    # --------------------------------------------------------

    def _create_filter_search_row(self, layout, search_widget):
        search_widget.setMinimumHeight(38)
        search_widget.setMinimumWidth(180)
        search_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

        layout.addWidget(search_widget, 0, 0, 1, 5)

        layout.setColumnStretch(0, 3)
        layout.setColumnStretch(1, 2)
        layout.setColumnStretch(2, 2)
        layout.setColumnStretch(3, 0)
        layout.setColumnStretch(4, 0)

    # --------------------------------------------------------
    # PAYMENTS LEDGER TAB
    # --------------------------------------------------------

    def _create_payments_tab(self):
        widget = QWidget()

        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)

        filter_card = QFrame()
        self._style_card(filter_card, "paymentsFilterCard")

        bar = QGridLayout(filter_card)
        bar.setContentsMargins(14, 12, 14, 12)
        bar.setHorizontalSpacing(10)
        bar.setVerticalSpacing(9)

        self.pay_search = DebouncedSearchBar(
            placeholder="Search receipt ref, M-PESA/card code, or cashier...",
            delay_ms=300,
        )

        self.pay_search.search_triggered.connect(
            self._on_payments_filter_changed
        )

        self.pay_method_combo = AnimatedComboBox()
        self.pay_method_combo.addItem("All Methods", "")
        self.pay_method_combo.addItem("Cash", "CASH")
        self.pay_method_combo.addItem("M-PESA", "MPESA")
        self.pay_method_combo.addItem("Card", "CARD")

        self.pay_method_combo.set_right_icon(
            create_filter_icon("payment")
        )

        self.pay_method_combo.currentIndexChanged.connect(
            self._on_payments_filter_changed
        )

        today = QDate.currentDate()

        self.pay_from_date = self._create_date_edit(today)
        self.pay_to_date = self._create_date_edit(today)

        self.pay_from_date.dateChanged.connect(
            self._on_payments_filter_changed
        )
        self.pay_to_date.dateChanged.connect(
            self._on_payments_filter_changed
        )

        self.btn_pay_today = QPushButton("Today")
        self._style_filter_button(
            self.btn_pay_today,
            "todayFilterButton",
        )
        self.btn_pay_today.setMinimumWidth(76)
        self.btn_pay_today.clicked.connect(
            self._set_payments_today
        )

        self.btn_pay_view = QPushButton("View Receipt")
        self._style_filter_button(
            self.btn_pay_view,
            "receiptButton",
        )
        self.btn_pay_view.setMinimumWidth(112)
        self.btn_pay_view.clicked.connect(
            self._view_selected_payment_sale
        )

        self._create_filter_search_row(
            bar,
            self.pay_search,
        )

        bar.addWidget(
            self._create_filter_field(
                "Method",
                self.pay_method_combo,
                130,
            ),
            1, 0,
        )

        bar.addWidget(
            self._create_filter_field(
                "From",
                self.pay_from_date,
                135,
            ),
            1, 1,
        )

        bar.addWidget(
            self._create_filter_field(
                "To",
                self.pay_to_date,
                135,
            ),
            1, 2,
        )

        bar.addWidget(self.btn_pay_today, 1, 3)
        bar.addWidget(self.btn_pay_view, 1, 4)

        bar.setColumnStretch(0, 2)
        bar.setColumnStretch(1, 2)
        bar.setColumnStretch(2, 2)
        bar.setColumnStretch(3, 0)
        bar.setColumnStretch(4, 0)

        self.payments_filter_card = filter_card

        layout.addWidget(filter_card)

        self.payments_table = create_table(
            [
                "Date & Time",
                "Sale Ref",
                "Method",
                "Amount",
                "Cashier",
                "Sale Status",
            ],
            sortable=True,
        )

        configure_payments_table(
            self.payments_table,
            widths=[155, 145, 110, 135, 150, 125],
            stretch_column=1,
        )

        self.payments_table.cellDoubleClicked.connect(
            lambda _r, _c: self._view_selected_payment_sale()
        )

        self.payments_empty = EmptyStateOverlay(
            self.payments_table,
            title="No payments found",
            subtitle=(
                "Completed POS payments will appear here. "
                "Try widening the date range."
            ),
        )

        self.payments_empty.show_empty()
        layout.addWidget(self.payments_table, 1)

        self.payments_pagination = _TablePaginationBar(
            page_size=DEFAULT_PAGE_SIZE
        )

        self.payments_pagination.page_changed.connect(
            self._on_payments_page_changed
        )

        layout.addWidget(self.payments_pagination)

        return widget

    # --------------------------------------------------------
    # SALES HISTORY TAB
    # --------------------------------------------------------

    def _create_sales_tab(self):
        widget = QWidget()

        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)

        filter_card = QFrame()
        self._style_card(filter_card, "salesFilterCard")

        bar = QGridLayout(filter_card)
        bar.setContentsMargins(14, 12, 14, 12)
        bar.setHorizontalSpacing(10)
        bar.setVerticalSpacing(9)

        self.sales_search = DebouncedSearchBar(
            placeholder="Search sale reference, cashier, or payment code...",
            delay_ms=300,
        )

        self.sales_search.search_triggered.connect(
            self._on_sales_filter_changed
        )

        self.sales_status_combo = AnimatedComboBox()
        self.sales_status_combo.addItem("All Statuses", "")
        self.sales_status_combo.addItem("Completed", "COMPLETED")
        self.sales_status_combo.addItem("Open", "OPEN")
        self.sales_status_combo.addItem("Voided", "VOID")

        self.sales_status_combo.set_right_icon(
            create_filter_icon("status")
        )

        self.sales_status_combo.currentIndexChanged.connect(
            self._on_sales_filter_changed
        )

        today = QDate.currentDate()

        self.sales_from_date = self._create_date_edit(today)
        self.sales_to_date = self._create_date_edit(today)

        self.sales_from_date.dateChanged.connect(
            self._on_sales_filter_changed
        )
        self.sales_to_date.dateChanged.connect(
            self._on_sales_filter_changed
        )

        self.btn_sales_view = QPushButton("View Receipt")
        self._style_filter_button(
            self.btn_sales_view,
            "receiptButton",
        )
        self.btn_sales_view.setMinimumWidth(112)
        self.btn_sales_view.clicked.connect(
            self._view_selected_sale
        )

        self._create_filter_search_row(
            bar,
            self.sales_search,
        )

        bar.addWidget(
            self._create_filter_field(
                "Status",
                self.sales_status_combo,
                135,
            ),
            1, 0,
        )

        bar.addWidget(
            self._create_filter_field(
                "From",
                self.sales_from_date,
                135,
            ),
            1, 1,
        )

        bar.addWidget(
            self._create_filter_field(
                "To",
                self.sales_to_date,
                135,
            ),
            1, 2,
        )

        bar.addWidget(self.btn_sales_view, 1, 4)

        bar.setColumnStretch(0, 2)
        bar.setColumnStretch(1, 2)
        bar.setColumnStretch(2, 2)
        bar.setColumnStretch(3, 0)
        bar.setColumnStretch(4, 0)

        self.sales_filter_card = filter_card

        layout.addWidget(filter_card)

        self.sales_table = create_table(
            [
                "Date & Time",
                "Sale Ref",
                "Cashier",
                "Items",
                "Total",
                "Paid",
                "Balance",
                "Methods",
                "Status",
            ],
            sortable=True,
        )

        configure_payments_table(
            self.sales_table,
            widths=[
                150, 130, 130, 75, 125,
                125, 125, 130, 115,
            ],
            stretch_column=1,
        )

        self.sales_table.cellDoubleClicked.connect(
            lambda _r, _c: self._view_selected_sale()
        )

        self.sales_empty = EmptyStateOverlay(
            self.sales_table,
            title="No sales found",
            subtitle="Recorded POS sales will appear here.",
        )

        self.sales_empty.show_empty()
        layout.addWidget(self.sales_table, 1)

        self.sales_pagination = _TablePaginationBar(
            page_size=DEFAULT_PAGE_SIZE
        )

        self.sales_pagination.page_changed.connect(
            self._on_sales_page_changed
        )

        layout.addWidget(self.sales_pagination)

        return widget

    # --------------------------------------------------------
    # FILTERS AND PAGE EVENTS
    # --------------------------------------------------------

    def _filter_by_method(self, method_code):
        self.tabs.setCurrentIndex(0)

        idx = self.pay_method_combo.findData(method_code)

        if idx >= 0:
            self.pay_method_combo.setCurrentIndex(idx)

    def _set_payments_today(self):
        today = QDate.currentDate()

        self.pay_from_date.blockSignals(True)
        self.pay_to_date.blockSignals(True)

        self.pay_from_date.setDate(today)
        self.pay_to_date.setDate(today)

        self.pay_from_date.blockSignals(False)
        self.pay_to_date.blockSignals(False)

        self._payments_page = 1
        self.load_payments(is_batch=False)

    def _on_payments_filter_changed(self, *_args):
        self._payments_page = 1
        self.load_payments(is_batch=False)

    def _on_payments_page_changed(self, page):
        self._payments_page = page
        self.load_payments(is_batch=False)

    def _on_sales_filter_changed(self, *_args):
        self._sales_page = 1
        self.load_sales(is_batch=False)

    def _on_sales_page_changed(self, page):
        self._sales_page = page
        self.load_sales(is_batch=False)

    def refresh_data(self):
        self.load_all()

    # --------------------------------------------------------
    # DATA LOADING
    # --------------------------------------------------------

    def load_all(self):
        self._batch.reset()

        self.load_payments(is_batch=True)
        self.load_sales(is_batch=True)

    def load_payments(self, is_batch=False):
        generation = self._payments_guard.next()

        if is_batch:
            self._batch.begin()

        params = {
            "page": self._payments_page,
            "date_from": self.pay_from_date.date().toString(
                "yyyy-MM-dd"
            ),
            "date_to": self.pay_to_date.date().toString(
                "yyyy-MM-dd"
            ),
        }

        search = self.pay_search.text().strip()

        if search:
            params["q"] = search

        method = self.pay_method_combo.currentData()

        if method:
            params["method"] = method

        api_client.get(
            endpoints.POS_PAYMENTS,
            params=params,
            timeout=15,
            owner=self,
            on_success=lambda data: self._on_payments_loaded(
                generation,
                data,
            ),
            on_error=lambda err: self._on_guarded_error(
                self._payments_guard,
                generation,
                "Unable to load payments",
                err,
                is_batch=is_batch,
            ),
            on_finished=(
                self._batch.end if is_batch else None
            ),
        )

    def _on_payments_loaded(self, generation, data):
        if not self._payments_guard.is_current(generation):
            return

        if (
            isinstance(data, dict)
            and isinstance(data.get("summary"), dict)
        ):
            summary = data["summary"]

            self.total_collected_value.setText(
                format_currency(
                    summary.get("total_collected", 0)
                )
            )

            self.cash_total_value.setText(
                format_currency(
                    summary.get("cash_total", 0)
                )
            )

            self.mpesa_total_value.setText(
                format_currency(
                    summary.get("mpesa_total", 0)
                )
            )

            self.card_total_value.setText(
                format_currency(
                    summary.get("card_total", 0)
                )
            )

        self.payments = extract_results(data)

        rows = []

        for payment in self.payments:
            method_key = (
                payment.get("method") or ""
            ).upper()

            method_text, method_color = METHOD_LABELS.get(
                method_key,
                (method_key or "-", "#334155"),
            )

            status_key = (
                payment.get("sale_status") or ""
            ).upper()

            status_text, status_color = STATUS_LABELS.get(
                status_key,
                (status_key or "-", "#334155"),
            )

            rows.append([
                make_table_item(
                    format_timestamp(payment.get("created_at")),
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    payment.get("sale_reference") or "-",
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    method_text,
                    align=LEFT_ALIGN,
                    color=method_color,
                ),
                make_table_item(
                    format_currency(payment.get("amount", 0)),
                    align=RIGHT_ALIGN,
                ),
                make_table_item(
                    payment.get("cashier") or "-",
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    status_text,
                    align=LEFT_ALIGN,
                    color=status_color,
                ),
            ])

        set_table_rows(
            self.payments_table,
            rows,
            alignments=[
                LEFT_ALIGN,
                LEFT_ALIGN,
                LEFT_ALIGN,
                RIGHT_ALIGN,
                LEFT_ALIGN,
                LEFT_ALIGN,
            ],
            row_data=self.payments,
        )

        search = self.pay_search.text().strip()

        self.payments_empty.set_visible_for_count(
            len(self.payments),
            title=(
                "No matching payments"
                if search
                else "No payments found"
            ),
            subtitle=(
                f'Nothing matched "{search}" '
                "for the selected dates and method."
                if search
                else (
                    "No payments were recorded "
                    "in the selected date range."
                )
            ),
        )

        self.payments_pagination.update_from_response(
            data,
            self._payments_page,
            len(self.payments),
        )

    def load_sales(self, is_batch=False):
        generation = self._sales_guard.next()

        if is_batch:
            self._batch.begin()

        params = {
            "page": self._sales_page,
            "date_from": self.sales_from_date.date().toString(
                "yyyy-MM-dd"
            ),
            "date_to": self.sales_to_date.date().toString(
                "yyyy-MM-dd"
            ),
        }

        search = self.sales_search.text().strip()

        if search:
            params["q"] = search

        sale_status = self.sales_status_combo.currentData()

        if sale_status:
            params["status"] = sale_status

        api_client.get(
            endpoints.POS_SALES,
            params=params,
            timeout=15,
            owner=self,
            on_success=lambda data: self._on_sales_loaded(
                generation,
                data,
            ),
            on_error=lambda err: self._on_guarded_error(
                self._sales_guard,
                generation,
                "Unable to load sales history",
                err,
                is_batch=is_batch,
            ),
            on_finished=(
                self._batch.end if is_batch else None
            ),
        )

    def _on_sales_loaded(self, generation, data):
        if not self._sales_guard.is_current(generation):
            return

        self.sales = extract_results(data)

        rows = []

        for sale in self.sales:
            status_key = (
                sale.get("status") or ""
            ).upper()

            status_text, status_color = STATUS_LABELS.get(
                status_key,
                (status_key or "-", "#334155"),
            )

            rows.append([
                make_table_item(
                    format_timestamp(sale.get("created_at")),
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    sale.get("reference") or "-",
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    sale.get("cashier") or "-",
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    str(sale.get("item_count", "-")),
                    align=CENTER_ALIGN,
                ),
                make_table_item(
                    format_currency(sale.get("total_amount", 0)),
                    align=RIGHT_ALIGN,
                ),
                make_table_item(
                    format_currency(sale.get("total_paid", 0)),
                    align=RIGHT_ALIGN,
                ),
                make_table_item(
                    format_currency(sale.get("balance", 0)),
                    align=RIGHT_ALIGN,
                ),
                make_table_item(
                    sale.get("payment_methods") or "-",
                    align=LEFT_ALIGN,
                ),
                make_table_item(
                    status_text,
                    align=LEFT_ALIGN,
                    color=status_color,
                ),
            ])

        set_table_rows(
            self.sales_table,
            rows,
            alignments=[
                LEFT_ALIGN,
                LEFT_ALIGN,
                LEFT_ALIGN,
                CENTER_ALIGN,
                RIGHT_ALIGN,
                RIGHT_ALIGN,
                RIGHT_ALIGN,
                LEFT_ALIGN,
                LEFT_ALIGN,
            ],
            row_data=self.sales,
        )

        search = self.sales_search.text().strip()

        self.sales_empty.set_visible_for_count(
            len(self.sales),
            title=(
                "No matching sales"
                if search
                else "No sales found"
            ),
            subtitle=(
                f'Nothing matched "{search}" '
                "for the selected filters."
                if search
                else (
                    "No sales were recorded "
                    "in the selected date range."
                )
            ),
        )

        self.sales_pagination.update_from_response(
            data,
            self._sales_page,
            len(self.sales),
        )

    # --------------------------------------------------------
    # ERROR HANDLING
    # --------------------------------------------------------

    def _on_guarded_error(
        self,
        guard,
        generation,
        prefix,
        err: APIError,
        is_batch=False,
    ):
        if not guard.is_current(generation):
            return

        self._batch.handle_error(
            self,
            "Payments",
            err,
            prefix=prefix,
            is_batch=is_batch,
        )

    # --------------------------------------------------------
    # RECEIPT VIEWING
    # --------------------------------------------------------

    def _open_sale_dialog(self, sale_id):
        dialog = SaleDetailDialog(
            sale_id=sale_id,
            can_void_completed=self._is_manager,
            parent=self,
        )

        dialog.sale_voided.connect(self.load_all)
        dialog.exec()

    def _view_selected_payment_sale(self):
        payment = get_selected_row_data(
            self.payments_table
        )

        if not payment or not payment.get("sale_id"):
            Notification.warning(
                self,
                "Payments",
                "Please select a payment row first.",
            )
            return

        self._open_sale_dialog(payment["sale_id"])

    def _view_selected_sale(self):
        sale = get_selected_row_data(
            self.sales_table
        )

        if not sale or not sale.get("id"):
            Notification.warning(
                self,
                "Payments",
                "Please select a sale row first.",
            )
            return

        self._open_sale_dialog(sale["id"])
