from decimal import Decimal
import html

from PySide6.QtCore import QMarginsF, QSizeF, Qt
from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from formatters import (
    format_compact_qty,
    format_currency,
    format_timestamp,
    payment_method_label,
    to_decimal,
)
from notifications import Notification
from settings_store import settings_store


def list_available_printers():
    names = []
    for info in QPrinterInfo.availablePrinters():
        name = info.printerName()
        if name and name not in names:
            names.append(name)
    return names


def _esc(value):
    return html.escape("" if value is None else str(value))


def _sale_reference(sale):
    for key in ("receipt_number", "sale_number", "reference", "invoice_number"):
        val = sale.get(key)
        if val:
            return str(val)
    sale_id = sale.get("id")
    return f"SALE-{sale_id}" if sale_id is not None else "RECEIPT"


def _cashier_name(sale):
    for key in ("cashier_name", "cashier_username", "user_name", "username"):
        val = sale.get(key)
        if val:
            return str(val)
    cashier = sale.get("cashier")
    if isinstance(cashier, dict):
        return str(cashier.get("username") or cashier.get("name") or "-")
    if cashier:
        return str(cashier)
    return "-"


def _extract_items(sale):
    items = sale.get("items")
    if isinstance(items, list):
        return items
    items = sale.get("sale_items")
    return items if isinstance(items, list) else []


def _extract_payments(sale):
    payments = sale.get("payments")
    return payments if isinstance(payments, list) else []


def build_receipt_html(sale, tendered=None, change_due=None, profile=None):
    store = profile if isinstance(profile, dict) else settings_store.store_profile()
    currency = store.get("currency") or settings_store.currency_symbol

    store_name = _esc(store.get("name") or "RA SUPERMARKET")
    tagline = _esc(store.get("tagline") or "")
    address = _esc(store.get("address") or "")
    phone = _esc(store.get("phone") or "")
    tax_pin = _esc(store.get("tax_pin") or "")
    header_note = _esc(store.get("header") or "")
    footer_note = _esc(store.get("footer") or "Thank you for shopping with us!")

    receipt_no = _esc(_sale_reference(sale))
    timestamp = _esc(
        format_timestamp(
            sale.get("completed_at")
            or sale.get("created_at")
            or sale.get("timestamp")
        )
    )
    cashier = _esc(_cashier_name(sale))
    customer = _esc(sale.get("customer_name") or "")

    items = _extract_items(sale)
    payments = _extract_payments(sale)

    item_rows = []
    computed_subtotal = Decimal("0")
    for item in items:
        name = _esc(
            item.get("product_name")
            or item.get("name")
            or (
                item.get("product", {}).get("name")
                if isinstance(item.get("product"), dict)
                else ""
            )
            or "Item"
        )
        qty = to_decimal(item.get("quantity", 1))
        unit_price = to_decimal(
            item.get("unit_price")
            if item.get("unit_price") is not None
            else item.get("price", 0)
        )
        line_total = to_decimal(
            item.get("line_total")
            if item.get("line_total") is not None
            else item.get("subtotal", qty * unit_price)
        )
        computed_subtotal += line_total

        qty_text = _esc(format_compact_qty(qty))
        unit_text = _esc(format_currency(unit_price, currency))
        total_text = _esc(format_currency(line_total, currency))

        item_rows.append(
            f"""
            <tr>
                <td colspan="3" class="item-name">{name}</td>
            </tr>
            <tr class="item-meta">
                <td class="left">{qty_text} x {unit_text}</td>
                <td></td>
                <td class="right bold">{total_text}</td>
            </tr>
            """
        )

    subtotal = to_decimal(
        sale.get("subtotal")
        if sale.get("subtotal") is not None
        else computed_subtotal
    )
    discount = to_decimal(
        sale.get("discount_amount")
        if sale.get("discount_amount") is not None
        else sale.get("discount", 0)
    )
    tax = to_decimal(
        sale.get("tax_amount")
        if sale.get("tax_amount") is not None
        else sale.get("tax", 0)
    )
    total = to_decimal(
        sale.get("total_amount")
        if sale.get("total_amount") is not None
        else sale.get("total", subtotal - discount + tax)
    )

    paid_total = Decimal("0")
    payment_rows = []
    for payment in payments:
        method = _esc(payment_method_label(payment.get("method")))
        amount = to_decimal(payment.get("amount", 0))
        paid_total += amount
        ref = payment.get("reference") or payment.get("transaction_reference") or ""
        ref_html = f'<div class="muted small">Ref: {_esc(ref)}</div>' if ref else ""
        payment_rows.append(
            f"""
            <tr>
                <td class="left">{method}{ref_html}</td>
                <td class="right">{_esc(format_currency(amount, currency))}</td>
            </tr>
            """
        )

    if sale.get("amount_paid") is not None and not payments:
        paid_total = to_decimal(sale.get("amount_paid"))

    effective_tendered = (
        to_decimal(tendered)
        if tendered is not None
        else (
            to_decimal(sale.get("cash_tendered"))
            if sale.get("cash_tendered") is not None
            else None
        )
    )
    effective_change = (
        to_decimal(change_due)
        if change_due is not None
        else (
            to_decimal(sale.get("change_due"))
            if sale.get("change_due") is not None
            else (
                max(Decimal("0"), effective_tendered - total)
                if effective_tendered is not None
                else None
            )
        )
    )

    header_lines = [f'<div class="store-name">{store_name}</div>']
    if tagline:
        header_lines.append(f'<div class="muted">{tagline}</div>')
    if address:
        header_lines.append(f"<div>{address}</div>")
    if phone:
        header_lines.append(f"<div>Tel: {phone}</div>")
    if tax_pin:
        header_lines.append(f"<div>PIN: {tax_pin}</div>")
    if header_note:
        header_lines.append(f'<div class="note">{header_note}</div>')

    meta_rows = [
        f'<tr><td class="left muted">Receipt #</td><td class="right bold">{receipt_no}</td></tr>',
        f'<tr><td class="left muted">Date</td><td class="right">{timestamp}</td></tr>',
        f'<tr><td class="left muted">Cashier</td><td class="right">{cashier}</td></tr>',
    ]
    if customer:
        meta_rows.append(
            f'<tr><td class="left muted">Customer</td><td class="right">{customer}</td></tr>'
        )

    summary_rows = [
        f'<tr><td class="left">Subtotal</td><td class="right">{_esc(format_currency(subtotal, currency))}</td></tr>'
    ]
    if discount > 0:
        summary_rows.append(
            f'<tr><td class="left">Discount</td><td class="right">-{_esc(format_currency(discount, currency))}</td></tr>'
        )
    if tax > 0:
        summary_rows.append(
            f'<tr><td class="left">Tax</td><td class="right">{_esc(format_currency(tax, currency))}</td></tr>'
        )
    summary_rows.append(
        f'<tr class="grand-total"><td class="left bold">TOTAL</td><td class="right bold">{_esc(format_currency(total, currency))}</td></tr>'
    )

    extra_payment_rows = []
    if effective_tendered is not None and effective_tendered > 0:
        extra_payment_rows.append(
            f'<tr><td class="left">Cash Tendered</td><td class="right">{_esc(format_currency(effective_tendered, currency))}</td></tr>'
        )
    elif paid_total > 0:
        extra_payment_rows.append(
            f'<tr><td class="left bold">Total Paid</td><td class="right bold">{_esc(format_currency(paid_total, currency))}</td></tr>'
        )
    if effective_change is not None and effective_change > 0:
        extra_payment_rows.append(
            f'<tr class="change-row"><td class="left bold">Change Due</td><td class="right bold">{_esc(format_currency(effective_change, currency))}</td></tr>'
        )

    items_html = "".join(item_rows) or (
        '<tr><td colspan="3" class="center muted">No items</td></tr>'
    )
    payments_section = ""
    if payment_rows or extra_payment_rows:
        payments_section = f"""
        <div class="divider"></div>
        <div class="section-label">PAYMENT DETAILS</div>
        <table class="full-table">
            {"".join(payment_rows)}
            {"".join(extra_payment_rows)}
        </table>
        """

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
        body {{
            font-family: "Consolas", "Courier New", monospace;
            font-size: 9.5pt;
            color: #111827;
            margin: 0;
            padding: 4px;
        }}
        .center {{ text-align: center; }}
        .left {{ text-align: left; }}
        .right {{ text-align: right; }}
        .bold {{ font-weight: bold; }}
        .muted {{ color: #4B5563; }}
        .small {{ font-size: 8.5pt; }}
        .store-name {{
            font-size: 13pt;
            font-weight: bold;
            letter-spacing: 0.5px;
            margin-bottom: 2px;
        }}
        .note {{
            margin-top: 4px;
            font-size: 8.5pt;
        }}
        .divider {{
            border-top: 1px dashed #9CA3AF;
            margin: 8px 0;
        }}
        .section-label {{
            font-size: 8.5pt;
            font-weight: bold;
            letter-spacing: 0.6px;
            color: #374151;
            margin-bottom: 4px;
        }}
        .full-table {{
            width: 100%;
            border-collapse: collapse;
        }}
        .full-table td {{
            padding: 2px 0;
            vertical-align: top;
        }}
        .item-name {{
            font-weight: bold;
            padding-top: 4px;
        }}
        .item-meta td {{
            padding-bottom: 4px;
            font-size: 9pt;
        }}
        .grand-total td {{
            font-size: 11pt;
            padding-top: 6px;
            border-top: 1px solid #111827;
        }}
        .change-row td {{
            font-size: 10pt;
            padding-top: 4px;
        }}
        .footer {{
            margin-top: 10px;
            text-align: center;
            font-size: 8.5pt;
            color: #374151;
        }}
    </style>
    </head>
    <body>
        <div class="center">
            {"".join(header_lines)}
        </div>
        <div class="divider"></div>
        <table class="full-table">
            {"".join(meta_rows)}
        </table>
        <div class="divider"></div>
        <div class="section-label">ITEMS</div>
        <table class="full-table">
            {items_html}
        </table>
        <div class="divider"></div>
        <table class="full-table">
            {"".join(summary_rows)}
        </table>
        {payments_section}
        <div class="divider"></div>
        <div class="footer">
            <div>{footer_note}</div>
            <div class="muted small" style="margin-top: 4px;">Goods once sold are not returnable without receipt</div>
        </div>
    </body>
    </html>
    """


def _prepare_document_and_printer(receipt_html, printer, paper_width_mm=None):
    width_mm = float(
        paper_width_mm
        if paper_width_mm is not None
        else settings_store.get_int("receipt/paper_width_mm", 80)
    )
    width_mm = max(50.0, min(width_mm, 210.0))

    document = QTextDocument()
    document.setHtml(receipt_html)
    text_width_pt = (width_mm - 6.0) * 72.0 / 25.4
    document.setTextWidth(text_width_pt)
    doc_height_pt = document.size().height()
    height_mm = max(100.0, (doc_height_pt * 25.4 / 72.0) + 18.0)

    page_size = QPageSize(
        QSizeF(width_mm, height_mm),
        QPageSize.Unit.Millimeter,
        "Receipt",
    )
    layout = QPageLayout(
        page_size,
        QPageLayout.Orientation.Portrait,
        QMarginsF(3.0, 3.0, 3.0, 3.0),
        QPageLayout.Unit.Millimeter,
    )
    printer.setPageLayout(layout)
    document.setPageSize(printer.pageRect(QPrinter.Unit.Point).size())
    return document


def print_receipt_html(
    receipt_html,
    parent=None,
    paper_width_mm=None,
    printer_name=None,
    prompt_dialog=False,
):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    target_printer = (
        printer_name if printer_name is not None else settings_store.printer_name
    )
    if target_printer:
        printer.setPrinterName(target_printer)

    document = _prepare_document_and_printer(
        receipt_html, printer, paper_width_mm=paper_width_mm
    )

    if prompt_dialog or not printer.isValid():
        dialog = QPrintDialog(printer, parent)
        dialog.setWindowTitle("Print Receipt")
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        document = _prepare_document_and_printer(
            receipt_html, printer, paper_width_mm=paper_width_mm
        )

    try:
        document.print_(printer)
        return True
    except Exception as err:
        if parent is not None:
            Notification.error(parent, "Print Failed", f"Could not print receipt:\n{err}")
        return False


def export_receipt_pdf(
    receipt_html,
    parent=None,
    default_filename="receipt.pdf",
    paper_width_mm=None,
):
    filepath, _ = QFileDialog.getSaveFileName(
        parent,
        "Save Receipt as PDF",
        default_filename,
        "PDF Files (*.pdf)",
    )
    if not filepath:
        return None
    if not filepath.lower().endswith(".pdf"):
        filepath = f"{filepath}.pdf"

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(filepath)

    try:
        document = _prepare_document_and_printer(
            receipt_html, printer, paper_width_mm=paper_width_mm
        )
        document.print_(printer)
        return filepath
    except Exception as err:
        if parent is not None:
            Notification.error(parent, "Export Failed", f"Could not save PDF:\n{err}")
        return None


class ReceiptPreviewDialog(QDialog):

    def __init__(self, sale, tendered=None, change_due=None, parent=None):
        super().__init__(parent)
        self.sale = sale or {}
        self.receipt_ref = _sale_reference(self.sale)
        self.receipt_html = build_receipt_html(
            self.sale, tendered=tendered, change_due=change_due
        )

        self.setWindowTitle(f"Receipt - {self.receipt_ref}")
        self.setMinimumSize(420, 600)
        self.resize(450, 660)
        self.setModal(True)

        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        header = QVBoxLayout()
        header.setSpacing(2)

        title = QLabel(f"Receipt {self.receipt_ref}")
        title.setObjectName("dialogTitle")
        subtitle = QLabel("Review, print, or save this customer receipt as PDF.")
        subtitle.setObjectName("dialogSubtitle")
        header.addWidget(title)
        header.addWidget(subtitle)
        root.addLayout(header)

        paper_frame = QFrame()
        paper_frame.setObjectName("card")
        paper_layout = QVBoxLayout(paper_frame)
        paper_layout.setContentsMargins(12, 12, 12, 12)

        self.viewer = QTextBrowser()
        self.viewer.setOpenExternalLinks(False)
        self.viewer.setFrameShape(QFrame.Shape.NoFrame)
        self.viewer.setStyleSheet("background-color: #FFFFFF; border: none;")
        self.viewer.setHtml(self.receipt_html)
        paper_layout.addWidget(self.viewer)

        root.addWidget(paper_frame, 1)

        actions = QHBoxLayout()
        actions.setSpacing(10)

        self.pdf_button = QPushButton("Save PDF")
        self.pdf_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pdf_button.setMinimumHeight(40)
        self.pdf_button.clicked.connect(self._on_save_pdf)

        self.print_button = QPushButton("Print Receipt")
        self.print_button.setObjectName("primaryButton")
        self.print_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.print_button.setMinimumHeight(40)
        self.print_button.clicked.connect(self._on_print)

        self.close_button = QPushButton("Close")
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.setMinimumHeight(40)
        self.close_button.clicked.connect(self.accept)

        actions.addWidget(self.pdf_button)
        actions.addStretch()
        actions.addWidget(self.close_button)
        actions.addWidget(self.print_button)
        root.addLayout(actions)

    def _on_print(self):
        default_printer = settings_store.printer_name
        printed = print_receipt_html(
            self.receipt_html,
            parent=self,
            prompt_dialog=not bool(default_printer),
        )
        if printed:
            Notification.success(self, "Receipt sent to printer.", title="Printed")

    def _on_save_pdf(self):
        safe_ref = "".join(
            ch if ch.isalnum() or ch in ("-", "_") else "_"
            for ch in self.receipt_ref
        )
        path = export_receipt_pdf(
            self.receipt_html,
            parent=self,
            default_filename=f"{safe_ref}.pdf",
        )
        if path:
            Notification.success(
                self,
                f"Receipt saved to:\n{path}",
                title="PDF Saved",
            )


def show_receipt(
    sale,
    parent=None,
    tendered=None,
    change_due=None,
    force_preview=False,
):
    profile = settings_store.store_profile()
    receipt_html = build_receipt_html(
        sale,
        tendered=tendered,
        change_due=change_due,
        profile=profile,
    )

    if not force_preview and profile.get("auto_print"):
        print_receipt_html(
            receipt_html,
            parent=parent,
            paper_width_mm=profile.get("paper_width_mm"),
            printer_name=profile.get("printer_name"),
            prompt_dialog=False,
        )
        if not profile.get("show_preview"):
            return

    if force_preview or profile.get("show_preview", True):
        dialog = ReceiptPreviewDialog(
            sale,
            tendered=tendered,
            change_due=change_due,
            parent=parent,
        )
        dialog.exec()